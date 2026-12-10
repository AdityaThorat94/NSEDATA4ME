from __future__ import annotations

from datetime import date

import pandas as pd
import pytest
from openpyxl import Workbook

from market_cap_ema import (
    _effective_period,
    _market_cap_class,
    build_classifications,
    compute_ema_breadth,
)
from symbol_master import EntityResolver


@pytest.mark.parametrize(
    ("rank", "expected"),
    [
        (1, "large_cap"),
        (100, "large_cap"),
        (101, "mid_cap"),
        (250, "mid_cap"),
        (251, "small_cap"),
        (500, "small_cap"),
        (501, "micro_cap"),
        (750, "micro_cap"),
    ],
)
def test_market_cap_rank_boundaries(rank, expected):
    assert _market_cap_class(rank) == expected


def test_amfi_report_effective_period_starts_after_report_half():
    assert _effective_period(date(2025, 6, 30)) == (
        date(2025, 7, 1),
        date(2025, 12, 31),
    )
    assert _effective_period(date(2025, 12, 31)) == (
        date(2026, 1, 1),
        date(2026, 6, 30),
    )


def test_build_classifications_creates_latest_750_for_following_half(tmp_path):
    source = tmp_path / "amfi"
    source.mkdir()
    path = source / "amfi.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["Average market capitalization during the six months ended 30 June 2025"])
    sheet.append(
        [
            "Sr. No.",
            "Company name",
            "ISIN",
            "BSE Symbol",
            "BSE average",
            "NSE Symbol",
            "NSE average",
            "MSEI Symbol",
            "MSEI average",
            "Average of All Exchanges",
            "Categorization as per SEBI Circular dated Oct 6, 2017",
        ]
    )
    for rank in range(1, 751):
        sheet.append(
            [
                rank,
                f"Company {rank}",
                f"ISIN{rank:08d}",
                f"BSE{rank}",
                1000 - rank,
                f"STOCK{rank}",
                1000 - rank,
                None,
                None,
                1000 - rank,
                "Small Cap",
            ]
        )
    workbook.save(path)

    history, latest = build_classifications(
        source, tmp_path / "store", resolver=EntityResolver()
    )

    assert len(history) == len(latest) == 750
    assert latest["rank"].iloc[[0, 99, 100, 249, 250, 499, 500, 749]].tolist() == [
        1, 100, 101, 250, 251, 500, 501, 750
    ]
    assert latest["market_cap_class"].iloc[[99, 100, 249, 250, 499, 500, 749]].tolist() == [
        "large_cap",
        "mid_cap",
        "mid_cap",
        "small_cap",
        "small_cap",
        "micro_cap",
        "micro_cap",
    ]
    assert latest["effective_start"].unique().tolist() == ["2025-07-01"]


def test_compute_ema_breadth_uses_only_valid_ema_observations(tmp_path):
    store = tmp_path / "store"
    store.mkdir()
    dates = pd.bdate_range("2024-01-01", periods=202)
    for key, closes in (
        ("rising", range(1, 203)),
        ("falling", range(202, 0, -1)),
        ("not_ready", range(1, 200)),
    ):
        pd.DataFrame(
            {
                "date": dates[: len(closes)],
                "close": list(closes),
                "adj_factor": 1.0,
            }
        ).to_parquet(store / f"{key}.parquet", index=False)
    classifications = pd.DataFrame(
        [
            {
                "effective_start": dates[0],
                "effective_end": dates[-1],
                "market_cap_class": "large_cap",
                "store_key": "rising",
            },
            {
                "effective_start": dates[0],
                "effective_end": dates[-1],
                "market_cap_class": "large_cap",
                "store_key": "not_ready",
            },
            {
                "effective_start": dates[0],
                "effective_end": dates[-1],
                "market_cap_class": "mid_cap",
                "store_key": "falling",
            },
        ]
    )

    result = compute_ema_breadth(classifications, store)

    assert list(result.columns) == [
        "date",
        "large_cap_above_200_ema_pct",
        "mid_cap_above_200_ema_pct",
        "small_cap_above_200_ema_pct",
        "micro_cap_above_200_ema_pct",
    ]
    first_valid = result.loc[result["large_cap_above_200_ema_pct"].notna()].iloc[0]
    assert first_valid["date"] == dates[199]
    assert first_valid["large_cap_above_200_ema_pct"] == 100
    assert first_valid["mid_cap_above_200_ema_pct"] == 0
    assert result["small_cap_above_200_ema_pct"].isna().all()
    assert result["micro_cap_above_200_ema_pct"].isna().all()
