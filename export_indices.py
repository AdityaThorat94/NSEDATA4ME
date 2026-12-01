"""Export one or more NSE index histories to a combined CSV."""

from __future__ import annotations

import argparse
import csv
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Optional

import pandas as pd

from loader import list_indices, load_index
from storage import canonical_index_name

OUTPUT_COLUMNS = [
    "date",
    "index",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "turnover_cr",
    "pe",
    "pb",
    "div_yield",
]


def _parse_date(value: str, label: str, line_number: int) -> date:
    value = value.strip()
    try:
        return date.fromisoformat(value)
    except ValueError:
        for fmt in ("%d-%b-%y", "%d-%b-%Y", "%d/%m/%Y", "%d-%m-%Y"):
            try:
                return datetime.strptime(value, fmt).date()
            except ValueError:
                pass
    raise ValueError(
        f"Row {line_number}: invalid {label} '{value}'. Use YYYY-MM-DD or a date like 25-Jun-25."
    )


def read_requests(path: Path) -> list[dict[str, str]]:
    """Read index, start_date, end_date rows; merge index aliases by their canonical name."""
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source)
            headers = {(name or "").strip().lower() for name in (reader.fieldnames or [])}
            index_header = next((h for h in ("index", "name") if h in headers), None)
            start_header = next((h for h in ("start_date", "start") if h in headers), None)
            end_header = next((h for h in ("end_date", "end") if h in headers), None)
            if index_header is None or start_header is None or end_header is None:
                raise ValueError(
                    "CSV needs index, start_date, and end_date columns; for example: index,start_date,end_date"
                )

            requests: dict[str, dict[str, str]] = {}
            for line_number, row in enumerate(reader, start=2):
                cleaned = {
                    (key or "").strip().lower(): (value or "").strip()
                    for key, value in row.items()
                }
                name = cleaned.get(index_header, "")
                if not name:
                    raise ValueError(f"Row {line_number}: index name is empty.")
                start = _parse_date(cleaned.get(start_header, ""), "start date", line_number)
                end = _parse_date(cleaned.get(end_header, ""), "end date", line_number)
                if start > end:
                    raise ValueError(f"Row {line_number}: start date is after end date.")
                key = canonical_index_name(name)
                if key in requests:
                    raise ValueError(f"Index '{name}' appears more than once (including aliases).")
                requests[key] = {
                    "name": name,
                    "start_date": start.isoformat(),
                    "end_date": end.isoformat(),
                }
    except OSError as exc:
        raise ValueError(f"Could not read input CSV '{path}': {exc}") from exc
    if not requests:
        raise ValueError("Input CSV has no index rows.")
    return list(requests.values())


def fetch_indices(requests: list[dict[str, str]]) -> pd.DataFrame:
    available = {canonical_index_name(name): name for name in list_indices()}
    unknown = [request["name"] for request in requests
               if canonical_index_name(request["name"]) not in available]
    if unknown:
        raise ValueError(
            "Unknown index name(s): " + ", ".join(unknown)
            + ". Run 'python export_indices.py --list-indices' to see available names."
        )

    frames = []
    for request in requests:
        canonical_key = canonical_index_name(request["name"])
        display_name = available[canonical_key]
        frame = load_index(
            display_name,
            start_date=request["start_date"],
            end_date=request["end_date"],
        )
        if not frame.empty:
            # Give renamed historical index series one consistent label in the export.
            frame["index"] = display_name
            frames.append(frame.loc[:, OUTPUT_COLUMNS])
    if not frames:
        return pd.DataFrame(columns=OUTPUT_COLUMNS)
    return (
        pd.concat(frames, ignore_index=True)
        .sort_values(["date", "index"])
        .reset_index(drop=True)
    )


def write_output(data: pd.DataFrame, input_path: Path, output_arg: Optional[str]) -> Path:
    if output_arg:
        output_path = Path(output_arg)
        if not output_path.is_absolute():
            output_path = Path.cwd() / output_path
    else:
        output_dir = Path.cwd() / "exports"
        output_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        output_path = output_dir / f"{input_path.stem}_indices_{stamp}.csv"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    data.to_csv(output_path, index=False, columns=OUTPUT_COLUMNS, encoding="utf-8-sig")
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Export daily NSE index data for date ranges listed in a CSV."
    )
    parser.add_argument(
        "input_csv",
        nargs="?",
        help="CSV with index, start_date, and end_date columns.",
    )
    parser.add_argument(
        "--list-indices",
        action="store_true",
        help="Print the index names available in the local database and exit.",
    )
    parser.add_argument(
        "--output",
        help="Optional output CSV path; otherwise create a timestamped file in exports/.",
    )
    args = parser.parse_args()

    if args.list_indices:
        names = list_indices()
        print(f"{len(names)} indices available in the local database:")
        print("\n".join(names))
        return 0
    if not args.input_csv:
        parser.error("provide an input CSV or use --list-indices")

    input_path = Path(args.input_csv)
    if not input_path.is_absolute():
        input_path = Path.cwd() / input_path
    try:
        requests = read_requests(input_path)
        data = fetch_indices(requests)
        output_path = write_output(data, input_path, args.output)
    except (ValueError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"Indices requested: {len(requests)}")
    print(f"Rows written: {len(data)}")
    if not data.empty:
        print(f"Date range returned: {data['date'].min().date()} to {data['date'].max().date()}")
    print(f"Output file: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
