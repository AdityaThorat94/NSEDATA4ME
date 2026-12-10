"""Update NSE index exports and merge them into the staging CSV."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from csv_sync import merge_csv
from export_indices import OUTPUT_COLUMNS
from export_indices_breadth_v2 import INDICES_OUTPUT, update_exports


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Update and sync the NSE indices CSV to a staging path."
    )
    parser.add_argument("--output", required=True, help="Staging indices CSV path.")
    args = parser.parse_args()

    update_exports(rewrite=False)
    indices = pd.read_csv(INDICES_OUTPUT)
    added, total = merge_csv(
        indices,
        Path(args.output),
        OUTPUT_COLUMNS,
        keys=["date", "index"],
    )
    print(
        f"[CSV_SYNC] added={added} total={total} "
        f"output={Path(args.output).resolve()}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
