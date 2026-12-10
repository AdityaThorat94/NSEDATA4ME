"""Sync the market-cap EMA breadth export into the staging workspace."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from csv_sync import merge_csv


SOURCE_PATH = (
    Path(__file__).resolve().parent
    / "exports"
    / "market_cap_ema_breadth.csv"
)
COLUMNS = [
    "date",
    "large_cap_above_200_ema_pct",
    "mid_cap_above_200_ema_pct",
    "small_cap_above_200_ema_pct",
    "micro_cap_above_200_ema_pct",
]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Sync market-cap EMA breadth data into a staging CSV."
    )
    parser.add_argument("--output", required=True, help="Staging market-cap CSV path.")
    parser.add_argument(
        "--source",
        type=Path,
        default=SOURCE_PATH,
        help="Source CSV path.",
    )
    args = parser.parse_args()

    if not args.source.exists():
        raise FileNotFoundError(f"Source market-cap breadth CSV not found: {args.source}")

    incoming = pd.read_csv(args.source)
    missing = [column for column in COLUMNS if column not in incoming.columns]
    if missing:
        raise ValueError(
            f"Source CSV '{args.source}' is missing columns: " + ", ".join(missing)
        )

    added, total = merge_csv(
        incoming,
        Path(args.output),
        COLUMNS,
        keys=["date"],
    )
    print(
        f"[CSV_SYNC] added={added} total={total} "
        f"output={Path(args.output).resolve()}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
