"""Build AMFI market-cap classifications and daily 200-EMA breadth by size bucket."""

from __future__ import annotations

import argparse
import re
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

import pandas as pd
from openpyxl import load_workbook

from config import STORE_DIR
from symbol_master import EntityResolver

ROOT_DIR = Path(__file__).resolve().parent
AMFI_DIR = ROOT_DIR / "Market Cap - AMFI"
OUTPUT_DIR = ROOT_DIR / "exports"
CLASSIFICATIONS_CSV = OUTPUT_DIR / "market_cap_classifications.csv"
LATEST_750_CSV = OUTPUT_DIR / "market_cap_latest_750.csv"
EMA_BREADTH_CSV = OUTPUT_DIR / "market_cap_ema_breadth.csv"

CLASSIFICATION_COLUMNS = [
    "report_date",
    "effective_start",
    "effective_end",
    "rank",
    "market_cap_class",
    "amfi_category",
    "company_name",
    "isin",
    "nse_symbol",
    "store_key",
    "price_match_status",
    "source_file",
]
EMA_BREADTH_COLUMNS = [
    "date",
    "large_cap_above_200_ema_pct",
    "mid_cap_above_200_ema_pct",
    "small_cap_above_200_ema_pct",
    "micro_cap_above_200_ema_pct",
]
CLASS_BY_RANK = {
    "large_cap": (1, 100),
    "mid_cap": (101, 250),
    "small_cap": (251, 500),
    "micro_cap": (501, 750),
}
PERCENT_COLUMN = {
    "large_cap": "large_cap_above_200_ema_pct",
    "mid_cap": "mid_cap_above_200_ema_pct",
    "small_cap": "small_cap_above_200_ema_pct",
    "micro_cap": "micro_cap_above_200_ema_pct",
}


def _market_cap_class(rank: int) -> str:
    for label, (first, last) in CLASS_BY_RANK.items():
        if first <= rank <= last:
            return label
    raise ValueError(f"AMFI rank {rank} is outside the supported range 1-750.")


def _effective_period(report_date: date) -> tuple[date, date]:
    if report_date.month == 6 and report_date.day == 30:
        return date(report_date.year, 7, 1), date(report_date.year, 12, 31)
    if report_date.month == 12 and report_date.day == 31:
        return date(report_date.year + 1, 1, 1), date(report_date.year + 1, 6, 30)
    raise ValueError(f"Unsupported AMFI report date: {report_date.isoformat()}")


def _report_date(title: str, source: Path) -> date:
    match = re.search(
        r"\bended[\s-]+(\d{1,2})[\s-]+([A-Za-z]+)[\s-]+(\d{4})",
        title,
        flags=re.IGNORECASE,
    )
    if match is None:
        raise ValueError(f"Could not read the six-month end date in '{source.name}'.")
    day, month, year = match.groups()
    for month_format in ("%B", "%b"):
        try:
            return datetime.strptime(
                f"{day} {month} {year}", f"%d {month_format} %Y"
            ).date()
        except ValueError:
            continue
    raise ValueError(f"Invalid report date in '{source.name}': {match.group(0)}")


def _cell_text(value: object) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    return "" if text in {"-", "—", "nan", "None"} else text


def _header_key(value: object) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value).lower())


def _resolve_price_key(
    resolver: EntityResolver,
    isin: str,
    symbol: str,
    effective_start: date,
    store_dir: Path,
) -> tuple[str, str]:
    key = resolver.key_for_isin(isin) if isin else None
    method = "isin"
    if key is None and symbol:
        key = resolver.key_for_symbol(symbol, on=effective_start)
        method = "symbol"
    if key is None:
        return "", "no_symbol_match" if symbol else "no_nse_symbol"
    if not (store_dir / f"{key.lower()}.parquet").exists():
        return key, "missing_price_file"
    return key, f"matched_{method}"


def read_amfi_workbook(
    path: Path,
    resolver: EntityResolver,
    store_dir: Path = STORE_DIR,
) -> pd.DataFrame:
    """Read the top 750 AMFI ranks and map them to the local security store."""
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        worksheet = workbook[workbook.sheetnames[0]]
        rows = list(worksheet.iter_rows(values_only=True))
    finally:
        workbook.close()
    if not rows:
        raise ValueError(f"AMFI workbook is empty: {path}")

    title = next((_cell_text(value) for value in rows[0] if _cell_text(value)), "")
    report_date = _report_date(title, path)
    effective_start, effective_end = _effective_period(report_date)

    header_index = next(
        (
            index
            for index, row in enumerate(rows)
            if row and _header_key(row[0]) == "srno"
        ),
        None,
    )
    if header_index is None:
        raise ValueError(f"Could not find the 'Sr. No.' header in '{path.name}'.")
    headers = [_header_key(value) for value in rows[header_index]]
    required = {
        "rank": "srno",
        "company": "companyname",
        "isin": "isin",
        "symbol": "nsesymbol",
        "amfi_category": "categorizationaspersebicirculardatedoct62017",
    }
    positions = {}
    for name, key in required.items():
        if key not in headers:
            raise ValueError(f"'{path.name}' is missing the required {name} column.")
        positions[name] = headers.index(key)

    entries = []
    seen_ranks = set()
    for row in rows[header_index + 1 :]:
        if positions["rank"] >= len(row) or row[positions["rank"]] is None:
            continue
        try:
            rank_value = float(row[positions["rank"]])
        except (TypeError, ValueError):
            continue
        if not rank_value.is_integer():
            raise ValueError(f"Invalid non-integer rank in '{path.name}': {rank_value}.")
        rank = int(rank_value)
        if not 1 <= rank <= 750:
            continue
        if rank in seen_ranks:
            raise ValueError(f"Rank {rank} appears more than once in '{path.name}'.")
        seen_ranks.add(rank)

        def value(column: str) -> str:
            position = positions[column]
            return _cell_text(row[position]) if position < len(row) else ""

        isin = value("isin")
        symbol = value("symbol").upper()
        store_key, match_status = _resolve_price_key(
            resolver, isin, symbol, effective_start, store_dir
        )
        entries.append(
            {
                "report_date": report_date.isoformat(),
                "effective_start": effective_start.isoformat(),
                "effective_end": effective_end.isoformat(),
                "rank": rank,
                "market_cap_class": _market_cap_class(rank),
                "amfi_category": value("amfi_category"),
                "company_name": value("company"),
                "isin": isin,
                "nse_symbol": symbol,
                "store_key": store_key,
                "price_match_status": match_status,
                "source_file": path.name,
            }
        )

    if seen_ranks != set(range(1, 751)):
        missing = sorted(set(range(1, 751)) - seen_ranks)
        raise ValueError(
            f"'{path.name}' must contain each rank 1–750 exactly once; "
            f"missing ranks include {missing[:10]}."
        )
    return pd.DataFrame(entries, columns=CLASSIFICATION_COLUMNS).sort_values("rank")


def build_classifications(
    source_dir: Path = AMFI_DIR,
    store_dir: Path = STORE_DIR,
    resolver: Optional[EntityResolver] = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Read every semiannual workbook and return history plus the latest top-750 list."""
    files = sorted(source_dir.glob("*.xlsx"))
    if not files:
        raise FileNotFoundError(f"No AMFI .xlsx reports found in '{source_dir}'.")
    resolver = resolver or EntityResolver.load()

    periods = []
    frames = []
    for path in files:
        frame = read_amfi_workbook(path, resolver, store_dir)
        report_date = date.fromisoformat(frame["report_date"].iloc[0])
        start = date.fromisoformat(frame["effective_start"].iloc[0])
        end = date.fromisoformat(frame["effective_end"].iloc[0])
        periods.append((report_date, start, end))
        frames.append(frame)

    periods.sort()
    for previous, current in zip(periods, periods[1:]):
        if current[1] != previous[2] + timedelta(days=1):
            raise ValueError(
                "AMFI reports must cover consecutive, non-overlapping half-years; "
                f"gap or overlap between {previous[0]} and {current[0]}."
            )

    history = pd.concat(frames, ignore_index=True).sort_values(
        ["effective_start", "rank"]
    )
    latest_report = max(frame["report_date"].iloc[0] for frame in frames)
    latest = history.loc[history["report_date"] == latest_report].sort_values("rank")
    return history.reset_index(drop=True), latest.reset_index(drop=True)


def write_classification_files(
    history: pd.DataFrame,
    latest: pd.DataFrame,
    output_dir: Path = OUTPUT_DIR,
) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    history_path = output_dir / CLASSIFICATIONS_CSV.name
    latest_path = output_dir / LATEST_750_CSV.name
    history.to_csv(
        history_path,
        index=False,
        columns=CLASSIFICATION_COLUMNS,
        encoding="utf-8-sig",
    )
    latest.to_csv(
        latest_path,
        index=False,
        columns=CLASSIFICATION_COLUMNS,
        encoding="utf-8-sig",
    )
    return history_path, latest_path


def compute_ema_breadth(
    classifications: pd.DataFrame,
    store_dir: Path = STORE_DIR,
) -> pd.DataFrame:
    """Calculate daily bucket percentages using adjusted close and a 200-observation EMA."""
    required = {"effective_start", "effective_end", "market_cap_class", "store_key"}
    missing = required - set(classifications.columns)
    if missing:
        raise ValueError(
            "Classification data is missing columns: " + ", ".join(sorted(missing))
        )

    rows = classifications.loc[classifications["store_key"].fillna("").astype(str) != ""].copy()
    rows["effective_start"] = pd.to_datetime(rows["effective_start"], errors="raise")
    rows["effective_end"] = pd.to_datetime(rows["effective_end"], errors="raise")
    unknown_classes = set(rows["market_cap_class"]) - set(CLASS_BY_RANK)
    if unknown_classes:
        raise ValueError(
            "Unknown market-cap class(es): " + ", ".join(sorted(unknown_classes))
        )

    signals = defaultdict(list)
    group_columns = ["effective_start", "effective_end", "market_cap_class"]
    for key, key_rows in rows.groupby("store_key", sort=False):
        price_path = store_dir / f"{str(key).lower()}.parquet"
        if not price_path.exists():
            raise FileNotFoundError(f"Price history for classified key '{key}' not found.")
        prices = pd.read_parquet(price_path, columns=["date", "close", "adj_factor"])
        if not {"date", "close", "adj_factor"} <= set(prices.columns):
            raise ValueError(f"Price file is missing required columns: {price_path}")
        dates = pd.to_datetime(prices["date"], errors="raise")
        if dates.isna().any():
            raise ValueError(f"Price file contains an invalid date: {price_path}")
        close = pd.to_numeric(prices["close"], errors="raise")
        adj_factor = pd.to_numeric(prices["adj_factor"], errors="raise")
        if adj_factor.isna().any() or (adj_factor <= 0).any():
            raise ValueError(f"Price file contains an invalid adj_factor: {price_path}")
        series = pd.DataFrame(
            {"date": dates, "close": close / adj_factor}
        ).drop_duplicates("date", keep="last").sort_values("date")
        adjusted_close = series.set_index("date")["close"]
        ema = adjusted_close.ewm(span=200, adjust=False, min_periods=200).mean()
        valid = adjusted_close.notna() & ema.notna()
        above = adjusted_close.gt(ema)

        for (start, end, market_class), _ in key_rows.groupby(
            group_columns, sort=False
        ):
            in_period = (adjusted_close.index >= start) & (adjusted_close.index <= end)
            selected = valid.to_numpy() & in_period
            if selected.any():
                signals[(start, end, market_class)].append(
                    pd.Series(
                        above.to_numpy()[selected].astype(float),
                        index=adjusted_close.index[selected],
                    )
                )

    period_frames = []
    period_keys = sorted({key[:2] for key in signals})
    for period in period_keys:
        buckets = {}
        for market_class, column in PERCENT_COLUMN.items():
            group_signals = signals.get((*period, market_class), [])
            if group_signals:
                values = pd.concat(group_signals, axis=1)
                buckets[column] = (values.mean(axis=1) * 100).round(2)
        if buckets:
            frame = pd.DataFrame(buckets).reindex(columns=EMA_BREADTH_COLUMNS[1:])
            frame.index.name = "date"
            period_frames.append(frame)

    if not period_frames:
        return pd.DataFrame(columns=EMA_BREADTH_COLUMNS)
    output = pd.concat(period_frames).sort_index()
    if output.index.has_duplicates:
        raise ValueError("Classification periods overlap; daily output has duplicate dates.")
    return output.reset_index().loc[:, EMA_BREADTH_COLUMNS]


def write_ema_breadth(
    data: pd.DataFrame,
    output_path: Path = EMA_BREADTH_CSV,
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    data.to_csv(
        output_path,
        index=False,
        columns=EMA_BREADTH_COLUMNS,
        encoding="utf-8-sig",
    )
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build AMFI market-cap classifications and daily 200-EMA breadth."
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--classifications-only",
        action="store_true",
        help="Create the historical and latest-750 classification CSVs only.",
    )
    mode.add_argument(
        "--compute-only",
        action="store_true",
        help="Calculate daily percentages from the existing classification CSV.",
    )
    args = parser.parse_args()

    try:
        if not args.compute_only:
            history, latest = build_classifications()
            history_path, latest_path = write_classification_files(history, latest)
            print(f"Classification history: {history_path} ({len(history)} rows)")
            print(f"Latest 750 list: {latest_path} ({len(latest)} rows)")
            if args.classifications_only:
                return 0

        classifications = pd.read_csv(
            CLASSIFICATIONS_CSV, keep_default_na=False
        )
        breadth = compute_ema_breadth(classifications)
        output_path = write_ema_breadth(breadth)
    except (FileNotFoundError, OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"Daily rows: {len(breadth)}")
    print(f"EMA breadth CSV: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
