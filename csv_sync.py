"""Idempotent, atomic CSV merging for staging exports."""

from __future__ import annotations

import os
from pathlib import Path

import pandas as pd


def merge_csv(
    incoming: pd.DataFrame,
    output_path: Path,
    columns: list[str],
    keys: list[str],
    date_column: str = "date",
) -> tuple[int, int]:
    """Upsert incoming rows, keep the last duplicate key, and write atomically."""
    missing = [column for column in columns if column not in incoming.columns]
    if missing:
        raise ValueError("Incoming data is missing columns: " + ", ".join(missing))
    if date_column not in keys:
        raise ValueError(f"The merge keys must include '{date_column}'.")

    incoming = incoming.loc[:, columns].copy()
    incoming[date_column] = pd.to_datetime(
        incoming[date_column], errors="raise"
    ).dt.strftime("%Y-%m-%d")

    existing = pd.DataFrame(columns=columns)
    if output_path.exists():
        existing = pd.read_csv(output_path)
        if list(existing.columns) != columns:
            raise ValueError(
                f"Existing CSV '{output_path}' has columns {list(existing.columns)!r}; "
                f"expected {columns!r}."
            )
        existing[date_column] = pd.to_datetime(
            existing[date_column], errors="raise"
        ).dt.strftime("%Y-%m-%d")

    existing_keys = set(
        map(tuple, existing.loc[:, keys].itertuples(index=False, name=None))
    )
    incoming_keys = set(
        map(tuple, incoming.loc[:, keys].itertuples(index=False, name=None))
    )
    added = len(incoming_keys - existing_keys)

    combined = pd.concat([existing, incoming], ignore_index=True)
    combined = (
        combined.drop_duplicates(subset=keys, keep="last")
        .sort_values(keys, kind="stable")
        .reset_index(drop=True)
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = output_path.with_suffix(output_path.suffix + ".tmp")
    combined.to_csv(
        temporary_path,
        index=False,
        columns=columns,
        encoding="utf-8",
        lineterminator="\n",
    )
    os.replace(temporary_path, output_path)
    return added, len(combined)
