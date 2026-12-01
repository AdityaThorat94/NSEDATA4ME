"""Small loopback-only HTTP API for retrieving adjusted NSE price history.

Run with: python api.py
"""

from __future__ import annotations

import argparse
import json
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pandas as pd

from loader import load_data, resolve_symbols

FIELDS = [
    "date",
    "symbol",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "deliv_qty",
    "deliv_pct",
]
MAX_TICKERS = 500


def _json_value(value: Any) -> Any:
    if pd.isna(value):
        return None
    if isinstance(value, (pd.Timestamp, date)):
        return value.isoformat()
    if hasattr(value, "item"):
        return value.item()
    return value


def fetch_prices(payload: Any) -> dict[str, Any]:
    """Validate a request and return its combined, adjusted daily price rows."""
    if not isinstance(payload, dict) or not isinstance(payload.get("stocks"), list):
        raise ValueError("Request must be a JSON object with a 'stocks' list.")
    stocks = payload["stocks"]
    if not stocks:
        raise ValueError("'stocks' must contain at least one ticker.")
    if len(stocks) > MAX_TICKERS:
        raise ValueError(f"A request can contain at most {MAX_TICKERS} tickers.")

    normalized = []
    seen = set()
    for item in stocks:
        if not isinstance(item, dict):
            raise ValueError("Each stock must have 'symbol' and 'start_date' fields.")
        symbol = item.get("symbol")
        start_date = item.get("start_date")
        if not isinstance(symbol, str) or not symbol.strip():
            raise ValueError("Each stock needs a non-empty string 'symbol'.")
        if not isinstance(start_date, str):
            raise ValueError(f"'{symbol}' needs a 'start_date' in YYYY-MM-DD format.")
        try:
            parsed_date = date.fromisoformat(start_date)
        except ValueError as exc:
            raise ValueError(f"Invalid start_date for '{symbol}'; use YYYY-MM-DD.") from exc
        canonical = symbol.strip().upper()
        normalized.append((canonical, parsed_date.isoformat()))

    unknown = []
    for symbol, _ in normalized:
        try:
            key = resolve_symbols([symbol], include_sme=True)[0]
        except KeyError:
            unknown.append(symbol)
            continue
        if key in seen:
            raise ValueError(f"More than one requested ticker refers to the same security (including '{symbol}').")
        seen.add(key)
    if unknown:
        raise ValueError("Unknown ticker(s): " + ", ".join(unknown))

    frames = []
    for symbol, start_date in normalized:
        frame = load_data(
            [symbol], start_date=start_date, adjusted=True, include_sme=True,
            columns=FIELDS,
        )
        if not frame.empty:
            frames.append(frame.loc[:, FIELDS])

    if frames:
        combined = pd.concat(frames, ignore_index=True).sort_values(
            ["date", "symbol"]
        ).reset_index(drop=True)
        records = [
            {field: _json_value(value) for field, value in row.items()}
            for row in combined.to_dict(orient="records")
        ]
        latest_date = combined["date"].max().date().isoformat()
    else:
        records = []
        latest_date = None
    return {"latest_date": latest_date, "row_count": len(records), "data": records}


class ApiHandler(BaseHTTPRequestHandler):
    server_version = "NSEDataLocalAPI/1.0"

    def _send_json(self, status: int, body: dict[str, Any]) -> None:
        encoded = json.dumps(body, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send_json(200, {"status": "ok", "service": "nse-data-api"})
        else:
            self._send_json(404, {"error": "Not found. Try GET /health or POST /v1/prices."})

    def do_POST(self) -> None:
        if self.path != "/v1/prices":
            self._send_json(404, {"error": "Not found. Use POST /v1/prices."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 1_000_000:
                raise ValueError("Request body must be between 1 byte and 1 MB.")
            payload = json.loads(self.rfile.read(length))
            result = fetch_prices(payload)
        except (ValueError, json.JSONDecodeError) as exc:
            self._send_json(400, {"error": str(exc)})
            return
        except Exception:
            self.log_error("Price request failed while reading the local database")
            self._send_json(500, {"error": "Could not read the local stock database."})
            return
        self._send_json(200, result)

    def log_message(self, fmt: str, *args: Any) -> None:
        print(f"[nse-api] {self.address_string()} - {fmt % args}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve local NSE stock history to a reviewer tool.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address (default: loopback only).")
    parser.add_argument("--port", type=int, default=8765, help="Port (default: 8765).")
    args = parser.parse_args()
    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        parser.error("For safety, the API can only bind to this computer (127.0.0.1).")
    server = ThreadingHTTPServer((args.host, args.port), ApiHandler)
    print(f"NSE data API ready at http://{args.host}:{args.port} (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping NSE data API...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
