import pandas as pd

from csv_sync import merge_csv


INDEX_COLUMNS = [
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


def index_row(date, name, close):
    return {
        "date": date,
        "index": name,
        "open": close,
        "high": close,
        "low": close,
        "close": close,
        "volume": 0,
        "turnover_cr": 0,
        "pe": 0,
        "pb": 0,
        "div_yield": 0,
    }


def test_merge_keeps_each_index_per_date_and_is_idempotent(tmp_path):
    output = tmp_path / "indices.csv"
    initial = pd.DataFrame(
        [
            index_row("2026-12-08", "Nifty 100", 100),
            index_row("2026-12-08", "Nifty 500", 500),
            index_row("2026-12-08", "Nifty 100", 99),
        ]
    )

    added, total = merge_csv(initial, output, INDEX_COLUMNS, ["date", "index"])

    assert (added, total) == (2, 2)
    exported = pd.read_csv(output)
    assert exported["index"].tolist() == ["Nifty 100", "Nifty 500"]
    assert exported.loc[0, "close"] == 99

    added, total = merge_csv(initial, output, INDEX_COLUMNS, ["date", "index"])

    assert (added, total) == (0, 2)
    assert list(pd.read_csv(output).columns) == INDEX_COLUMNS


def test_merge_upserts_rows_and_sorts_by_date(tmp_path):
    output = tmp_path / "breadth.csv"
    columns = ["date", "advances"]
    existing = pd.DataFrame(
        [
            {"date": "2026-12-09", "advances": 20},
            {"date": "2026-12-08", "advances": 10},
        ]
    )
    merge_csv(existing, output, columns, ["date"])

    incoming = pd.DataFrame(
        [
            {"date": "2026-12-09", "advances": 21},
            {"date": "2026-12-07", "advances": 5},
        ]
    )
    added, total = merge_csv(incoming, output, columns, ["date"])

    exported = pd.read_csv(output)
    assert (added, total) == (1, 3)
    assert exported["date"].tolist() == [
        "2026-12-07",
        "2026-12-08",
        "2026-12-09",
    ]
    assert exported["advances"].tolist() == [5, 10, 21]
