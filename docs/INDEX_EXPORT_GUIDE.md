# Exporting NSE index data

This command exports index history from the local database. It does not need `api.py` to be running and does not download new data. Run `sync.py` first if you need the database updated.

## See available indices

From PowerShell in the repository folder:

```powershell
.venv\Scripts\python export_indices.py --list-indices
```

The list comes from the local database. It currently includes 200 indices. Use `Nifty 50` and `Nifty 500` for the main benchmarks discussed so far. The older name `CNX 500` is also recognized as an alias for `Nifty 500`.

## Prepare the date ranges

Create an input CSV in the repository folder, for example `indices_demo.csv`:

```csv
index,start_date,end_date
Nifty 50,2025-01-01,2025-06-30
Nifty 500,2025-01-01,2025-06-30
```

Dates can also use the Excel style `25-Jun-25`. Each index should appear once, with the full period you want. `end_date` is included in the results.

## Create the combined output

Run:

```powershell
.venv\Scripts\python export_indices.py indices_demo.csv
```

The command creates a timestamped combined CSV under `exports/`, such as `exports/indices_demo_indices_20261201_143015_123456.csv`. Later runs create separate files and leave prior outputs in place.

The output contains one row per index per trading day, with these columns:

`date`, `index`, `open`, `high`, `low`, `close`, `volume`, `turnover_cr`, `pe`, `pb`, `div_yield`.

Index OHLC values are the NSE index values as stored; the stock split/bonus adjustments do not apply to indices. If an index name is not recognized, the command reports it and points you to `--list-indices`. A valid date range with no available observations produces a CSV with headers and no data rows.

To choose a fixed output path instead, add `--output exports/indices_demo.csv`. That exact file is overwritten on subsequent runs.

## Maintain the combined V2 exports

The combined command uses the four fixed indices listed in `indices_breadth.csv` and maintains
`exports/breadth_v2.csv` and `exports/indices_v2.csv`. Run it from the repository folder:

```powershell
.venv\Scripts\python export_indices_breadth_v2.py
```

Answer **no** to append each file's missing dates through today. On the first run, both files start
with data from 2026-11-01 through 2026-11-27; later runs continue after each file's latest date.
Answer **yes** to replace both files, then enter one shared start and end date. The date prompts
default to the initial 2026-11-01 through 2026-11-27 range.
