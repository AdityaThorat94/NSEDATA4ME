"""Backfill and sync archive-derived daily market breadth to a staging CSV."""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

import pandas as pd

from breadth import BREADTH_COLUMNS, load_breadth
from csv_sync import merge_csv


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Export all locally computed NSE market breadth rows, backfilling "
            "dates absent from the staging CSV."
        )
    )
    parser.add_argument("--output", required=True, help="Staging breadth CSV path.")
    args = parser.parse_args()

    breadth = load_breadth()
    if breadth.empty:
        raise RuntimeError(
            "No local breadth data is available. Ingest the local NSE archives "
            "and rebuild the breadth store before exporting."
        )
    missing = [column for column in BREADTH_COLUMNS if column not in breadth.columns]
    if missing:
        raise ValueError("Local breadth data is missing columns: " + ", ".join(missing))

    breadth = breadth.loc[:, BREADTH_COLUMNS].copy()
    breadth["date"] = pd.to_datetime(breadth["date"], errors="raise")
    breadth = breadth.loc[breadth["date"].dt.date <= date.today()]

    added, total = merge_csv(
        breadth,
        Path(args.output),
        BREADTH_COLUMNS,
        keys=["date"],
    )
    print(
        f"[CSV_SYNC] added={added} total={total} "
        f"output={Path(args.output).resolve()}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
