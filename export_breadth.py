"""Export market breadth rows for an inclusive date range to CSV."""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from config import BREADTH_FILE


def _parse_date(value: str, label: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError(f"Invalid {label} '{value}'. Use YYYY-MM-DD.") from exc


def load_breadth_range(start_date: str, end_date: str) -> pd.DataFrame:
    """Load breadth rows whose dates fall between the inclusive bounds."""
    start = _parse_date(start_date, "start date")
    end = _parse_date(end_date, "end date")
    if start > end:
        raise ValueError("Start date is after end date.")
    if not BREADTH_FILE.exists():
        raise FileNotFoundError(f"Breadth data not found: {BREADTH_FILE}")

    data = pd.read_parquet(BREADTH_FILE)
    if "date" not in data.columns:
        raise ValueError(f"Breadth data has no 'date' column: {BREADTH_FILE}")

    dates = pd.to_datetime(data["date"], errors="raise")
    selected = data.loc[
        dates.between(pd.Timestamp(start), pd.Timestamp(end))
    ].copy()
    selected["date"] = dates.loc[selected.index]
    return selected.sort_values("date").reset_index(drop=True)


def write_output(data: pd.DataFrame, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    data.to_csv(output_path, index=False, encoding="utf-8-sig")
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Export market breadth data between two inclusive dates."
    )
    parser.add_argument("start_date", help="First date, in YYYY-MM-DD format.")
    parser.add_argument("end_date", help="Last date, in YYYY-MM-DD format.")
    parser.add_argument(
        "--output",
        help="Output CSV path; defaults to exports/breadth_<start>_<end>.csv.",
    )
    args = parser.parse_args()

    try:
        data = load_breadth_range(args.start_date, args.end_date)
        if args.output:
            output_path = Path(args.output)
            if not output_path.is_absolute():
                output_path = Path.cwd() / output_path
        else:
            output_path = (
                Path.cwd()
                / "exports"
                / f"breadth_{args.start_date}_{args.end_date}.csv"
            )
        write_output(data, output_path)
    except (FileNotFoundError, OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"Rows written: {len(data)}")
    if not data.empty:
        first_date = data["date"].min().date()
        last_date = data["date"].max().date()
        print(f"Date range returned: {first_date} to {last_date}")
    print(f"Output file: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
