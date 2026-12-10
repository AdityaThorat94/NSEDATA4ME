from datetime import date

import pandas as pd
import pytest

import export_indices_breadth_v2 as export_v2


def test_first_incremental_run_uses_requested_initial_period(tmp_path, monkeypatch):
    calls = []

    def fake_breadth(start, end):
        calls.append(("breadth", start, end))
        return pd.DataFrame(
            {"date": pd.to_datetime(["2026-11-02"]), "universe": [10]}
        ).reindex(columns=export_v2.BREADTH_COLUMNS)

    def fake_indices(requests):
        calls.append(("indices", requests[0]["start_date"], requests[0]["end_date"]))
        return pd.DataFrame(
            {
                "date": pd.to_datetime(["2026-11-02"]),
                "index": ["Nifty 100"],
                "open": [1.0],
                "high": [1.0],
                "low": [1.0],
                "close": [1.0],
                "volume": [1],
                "turnover_cr": [1.0],
                "pe": [1.0],
                "pb": [1.0],
                "div_yield": [1.0],
            }
        )

    monkeypatch.setattr(export_v2, "load_breadth_range", fake_breadth)
    monkeypatch.setattr(export_v2, "fetch_indices", fake_indices)

    breadth_path, indices_path = export_v2.update_exports(
        rewrite=False, today=date(2026, 12, 10), output_dir=tmp_path
    )

    assert calls == [
        ("breadth", "2026-11-01", "2026-11-27"),
        ("indices", "2026-11-01", "2026-11-27"),
    ]
    assert breadth_path.name == "breadth_v2.csv"
    assert indices_path.name == "indices_v2.csv"
    assert len(pd.read_csv(breadth_path)) == 1
    assert len(pd.read_csv(indices_path)) == 1


def test_incremental_run_starts_after_each_existing_last_date(tmp_path, monkeypatch):
    breadth = pd.DataFrame(
        {"date": ["2026-11-27"], **{c: [0] for c in export_v2.BREADTH_COLUMNS[1:]}}
    )
    indices = pd.DataFrame(
        {
            "date": ["2026-11-26"],
            "index": ["Nifty 100"],
            **{c: [0] for c in export_v2.INDEX_COLUMNS[2:]},
        }
    )
    breadth.to_csv(tmp_path / "breadth_v2.csv", index=False)
    indices.to_csv(tmp_path / "indices_v2.csv", index=False)
    calls = []

    def fake_breadth(start, end):
        calls.append(("breadth", start, end))
        return pd.DataFrame(columns=export_v2.BREADTH_COLUMNS)

    def fake_indices(requests):
        calls.append(("indices", requests[0]["start_date"], requests[0]["end_date"]))
        return pd.DataFrame(columns=export_v2.INDEX_COLUMNS)

    monkeypatch.setattr(export_v2, "load_breadth_range", fake_breadth)
    monkeypatch.setattr(export_v2, "fetch_indices", fake_indices)

    export_v2.update_exports(
        rewrite=False, today=date(2026, 12, 10), output_dir=tmp_path
    )

    assert calls == [
        ("breadth", "2026-11-28", "2026-12-10"),
        ("indices", "2026-11-27", "2026-12-10"),
    ]
    assert len(pd.read_csv(tmp_path / "breadth_v2.csv")) == 1
    assert len(pd.read_csv(tmp_path / "indices_v2.csv")) == 1


def test_rewrite_requires_a_valid_common_range():
    with pytest.raises(ValueError, match="required"):
        export_v2.update_exports(rewrite=True)
    with pytest.raises(ValueError, match="after end date"):
        export_v2.update_exports(
            rewrite=True, start_date="2026-11-28", end_date="2026-11-27"
        )
