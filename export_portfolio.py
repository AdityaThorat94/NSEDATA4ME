"""Read a ticker/start-date CSV, request data from the local API, and save a CSV."""

from __future__ import annotations

import argparse
import csv
import json
import sys
import urllib.error
import urllib.request
from datetime import date, datetime
from pathlib import Path
from typing import Any, Optional

from api import FIELDS

API_URL = "http://127.0.0.1:8765/v1/prices"


def _parse_date(value: str) -> date:
    """Accept ISO dates and common Excel-style dates such as 25-Jun-25."""
    value = value.strip()
    try:
        return date.fromisoformat(value)
    except ValueError:
        for fmt in ("%d-%b-%y", "%d-%b-%Y", "%d/%m/%Y", "%d-%m-%Y"):
            try:
                return datetime.strptime(value, fmt).date()
            except ValueError:
                pass
    raise ValueError("Use YYYY-MM-DD or a date like 25-Jun-25.")


def read_portfolio(path: Path) -> list[dict[str, str]]:
    """Read ticker/date columns and merge repeated tickers at their earliest date."""
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source)
            headers = {(name or "").strip().lower() for name in (reader.fieldnames or [])}
            symbol_header = next((h for h in ("symbol", "ticker") if h in headers), None)
            date_header = next((h for h in ("start_date", "date") if h in headers), None)
            if symbol_header is None or date_header is None:
                raise ValueError("CSV needs ticker and date columns, for example: SYMBOL,Date")
            # Normalize headers, date formats, and repeated transactions per ticker.
            earliest_by_symbol: dict[str, date] = {}
            for line_number, row in enumerate(reader, start=2):
                cleaned = {(key or "").strip().lower(): (value or "").strip()
                           for key, value in row.items()}
                symbol = cleaned.get(symbol_header, "")
                start_date = cleaned.get(date_header, "")
                if not symbol:
                    raise ValueError(f"Row {line_number}: ticker is empty.")
                try:
                    parsed = _parse_date(start_date)
                except ValueError as exc:
                    raise ValueError(
                        f"Row {line_number}: invalid date '{start_date}'. {exc}"
                    ) from exc
                canonical_symbol = symbol.upper()
                if canonical_symbol not in earliest_by_symbol or parsed < earliest_by_symbol[canonical_symbol]:
                    earliest_by_symbol[canonical_symbol] = parsed
    except OSError as exc:
        raise ValueError(f"Could not read input CSV '{path}': {exc}") from exc
    if not earliest_by_symbol:
        raise ValueError("Input CSV has no ticker rows.")
    return [
        {"symbol": symbol, "start_date": start.isoformat()}
        for symbol, start in earliest_by_symbol.items()
    ]


def request_prices(stocks: list[dict[str, str]], api_url: str) -> dict[str, Any]:
    body = json.dumps({"stocks": stocks}).encode("utf-8")
    request = urllib.request.Request(
        api_url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        try:
            message = json.loads(detail).get("error", detail)
        except (json.JSONDecodeError, AttributeError):
            message = detail
        raise ValueError(f"API returned HTTP {exc.code}: {message}") from exc
    except urllib.error.URLError as exc:
        raise ValueError(
            f"Cannot reach {api_url}. Start the API first with '.venv\\Scripts\\python api.py'."
        ) from exc


def write_output(data: list[dict[str, Any]], input_path: Path, output_arg: Optional[str]) -> Path:
    if output_arg:
        output_path = Path(output_arg)
        if not output_path.is_absolute():
            output_path = Path.cwd() / output_path
    else:
        output_dir = Path.cwd() / "exports"
        output_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        output_path = output_dir / f"{input_path.stem}_data_{stamp}.csv"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8-sig", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(data)
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Export combined adjusted daily prices for tickers listed in a CSV."
    )
    parser.add_argument("input_csv", help="CSV containing ticker/symbol and date/start_date columns.")
    parser.add_argument("--output", help="Optional output CSV path; otherwise create a timestamped file in exports/.")
    parser.add_argument("--api-url", default=API_URL, help=f"Local price API URL (default: {API_URL}).")
    args = parser.parse_args()

    try:
        input_path = Path(args.input_csv)
        if not input_path.is_absolute():
            input_path = Path.cwd() / input_path
        stocks = read_portfolio(input_path)
        result = request_prices(stocks, args.api_url)
        output_path = write_output(result.get("data", []), input_path, args.output)
    except (ValueError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"Tickers requested: {len(stocks)}")
    print(f"Rows written: {result.get('row_count', len(result.get('data', [])))}")
    print(f"Latest date returned: {result.get('latest_date') or 'no matching data'}")
    print(f"Output file: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
