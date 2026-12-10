"""Maintain fixed breadth and index CSV exports with optional incremental updates."""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Optional, Union

import pandas as pd

from breadth import BREADTH_COLUMNS
from export_indices import OUTPUT_COLUMNS as INDEX_COLUMNS
from export_indices import fetch_indices
from export_breadth import load_breadth_range

ROOT_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT_DIR / "exports"
BREADTH_OUTPUT = OUTPUT_DIR / "breadth_v2.csv"
INDICES_OUTPUT = OUTPUT_DIR / "indices_v2.csv"

# Fixed to the index universe currently listed in indices_breadth.csv.
INDEX_NAMES = (
    "Nifty 100",
    "Nifty 500",
    "Nifty Midcap 150",
    "Nifty Smallcap 250",
)

INITIAL_START = date(2026, 11, 1)
INITIAL_END = date(2026, 11, 27)
DateInput = Union[str, date]


def _parse_date(value: DateInput, label: str) -> date:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(value.strip())
    except ValueError as exc:
        raise ValueError(f"Invalid {label} '{value}'. Use YYYY-MM-DD.") from exc


def _read_existing(path: Path, columns: list[str]) -> Optional[pd.DataFrame]:
    if not path.exists():
        return None
    data = pd.read_csv(path)
    missing = [column for column in columns if column not in data.columns]
    if missing:
        raise ValueError(
            f"Existing export '{path}' is missing required column(s): "
            + ", ".join(missing)
        )
    data = data.loc[:, columns]
    if not data.empty:
        data["date"] = pd.to_datetime(data["date"], errors="raise")
    return data


def _incremental_range(
    existing: Optional[pd.DataFrame], today: date
) -> tuple[date, date]:
    if existing is None or existing.empty:
        return INITIAL_START, INITIAL_END
    last_date = pd.to_datetime(existing["date"], errors="raise").max().date()
    return last_date + timedelta(days=1), today


def _merge_data(
    existing: Optional[pd.DataFrame],
    new_data: pd.DataFrame,
    columns: list[str],
    keys: list[str],
) -> pd.DataFrame:
    frames = [frame.loc[:, columns] for frame in (existing, new_data) if frame is not None]
    if not frames:
        return pd.DataFrame(columns=columns)
    combined = pd.concat(frames, ignore_index=True)
    if combined.empty:
        return combined
    combined["date"] = pd.to_datetime(combined["date"], errors="raise")
    return (
        combined.sort_values(keys)
        .drop_duplicates(subset=keys, keep="last")
        .reset_index(drop=True)
    )


def _load_range(
    start: date, end: date, today: date, columns: list[str], kind: str
) -> pd.DataFrame:
    if start > end or start > today:
        return pd.DataFrame(columns=columns)
    end = min(end, today)
    start_text, end_text = start.isoformat(), end.isoformat()
    if kind == "breadth":
        return load_breadth_range(start_text, end_text)
    requests = [
        {
            "name": name,
            "start_date": start_text,
            "end_date": end_text,
        }
        for name in INDEX_NAMES
    ]
    return fetch_indices(requests)


def update_exports(
    *,
    rewrite: bool,
    start_date: Optional[DateInput] = None,
    end_date: Optional[DateInput] = None,
    today: Optional[date] = None,
    output_dir: Optional[Path] = None,
) -> tuple[Path, Path]:
    """Rewrite both exports for a range or append each export's missing tail."""
    today = today or date.today()
    output_dir = output_dir or OUTPUT_DIR
    breadth_path = output_dir / BREADTH_OUTPUT.name
    indices_path = output_dir / INDICES_OUTPUT.name

    if rewrite:
        if start_date is None or end_date is None:
            raise ValueError("A start date and end date are required when rewriting.")
        start = _parse_date(start_date, "start date")
        end = _parse_date(end_date, "end date")
        if start > end:
            raise ValueError("Start date is after end date.")
        breadth_existing = indices_existing = None
        breadth_start = indices_start = start
        breadth_end = indices_end = end
    else:
        breadth_existing = _read_existing(breadth_path, BREADTH_COLUMNS)
        indices_existing = _read_existing(indices_path, INDEX_COLUMNS)
        breadth_start, breadth_end = _incremental_range(breadth_existing, today)
        indices_start, indices_end = _incremental_range(indices_existing, today)

    breadth_new = _load_range(
        breadth_start, breadth_end, today, BREADTH_COLUMNS, "breadth"
    )
    indices_new = _load_range(
        indices_start, indices_end, today, INDEX_COLUMNS, "indices"
    )
    breadth_data = _merge_data(
        breadth_existing, breadth_new, BREADTH_COLUMNS, ["date"]
    )
    indices_data = _merge_data(
        indices_existing, indices_new, INDEX_COLUMNS, ["date", "index"]
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    breadth_data.to_csv(
        breadth_path,
        index=False,
        columns=BREADTH_COLUMNS,
        encoding="utf-8-sig",
        date_format="%Y-%m-%d",
    )
    indices_data.to_csv(
        indices_path,
        index=False,
        columns=INDEX_COLUMNS,
        encoding="utf-8-sig",
        date_format="%Y-%m-%d",
    )
    return breadth_path, indices_path


def _prompt_yes_no(prompt: str) -> bool:
    while True:
        answer = input(prompt).strip().lower()
        if answer in {"y", "yes"}:
            return True
        if answer in {"n", "no", ""}:
            return False
        print("Please answer yes or no.")


def _prompt_date(label: str, default: date) -> date:
    value = input(f"{label} (YYYY-MM-DD) [{default.isoformat()}]: ").strip()
    return _parse_date(value or default.isoformat(), label)


def main() -> int:
    rewrite = _prompt_yes_no("Rewrite all data? [y/N]: ")
    try:
        if rewrite:
            start = _prompt_date("Start date", INITIAL_START)
            end = _prompt_date("End date", INITIAL_END)
            paths = update_exports(rewrite=True, start_date=start, end_date=end)
        else:
            paths = update_exports(rewrite=False)
    except (FileNotFoundError, OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    for label, path in (("Breadth", paths[0]), ("Indices", paths[1])):
        data = pd.read_csv(path)
        print(f"{label} rows: {len(data)}")
        if not data.empty:
            print(f"{label} date range: {data['date'].min()} to {data['date'].max()}")
        print(f"{label} output: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
