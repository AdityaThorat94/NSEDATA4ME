from __future__ import annotations

import pandas as pd
import pytest

import export_breadth


def test_load_breadth_range_includes_both_bounds_and_writes_csv(tmp_path, monkeypatch):
    source = tmp_path / "breadth.parquet"
    output = tmp_path / "nested" / "breadth.csv"
    pd.DataFrame(
        {
            "date": pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-03"]),
            "advances": [10, 20, 30],
        }
    ).to_parquet(source, index=False)
    monkeypatch.setattr(export_breadth, "BREADTH_FILE", source)

    data = export_breadth.load_breadth_range("2024-01-02", "2024-01-03")
    result = export_breadth.write_output(data, output)

    assert data["advances"].tolist() == [20, 30]
    assert result == output
    exported = pd.read_csv(output)
    assert exported["advances"].tolist() == [20, 30]
    assert exported["date"].tolist() == ["2024-01-02", "2024-01-03"]


@pytest.mark.parametrize(
    ("start_date", "end_date", "message"),
    [
        ("2024-01-03", "2024-01-02", "Start date is after end date"),
        ("01-02-2024", "2024-01-03", "Use YYYY-MM-DD"),
    ],
)
def test_load_breadth_range_rejects_invalid_date_ranges(
    tmp_path, monkeypatch, start_date, end_date, message
):
    source = tmp_path / "breadth.parquet"
    pd.DataFrame({"date": pd.to_datetime(["2024-01-01"])}).to_parquet(
        source, index=False
    )
    monkeypatch.setattr(export_breadth, "BREADTH_FILE", source)

    with pytest.raises(ValueError, match=message):
        export_breadth.load_breadth_range(start_date, end_date)
