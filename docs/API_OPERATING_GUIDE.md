# Operating the local stock data API

This API lets a separate portfolio reviewer request daily stock data from this repository. It reads the local database through `loader.py`; it does not download or update market data itself.

## 1. Keep the database current

Run the normal sync command after market data is published (usually after 18:00 IST):

```powershell
.venv\Scripts\python sync.py
```

The API returns data through the latest date already present in the local database. Syncing first makes newer dates available.

## 2. Start the API

Open PowerShell in the repository folder and run:

```powershell
.venv\Scripts\python api.py
```

Leave this window open while the reviewer uses the API. It listens only on this computer at `http://127.0.0.1:8765`. Press `Ctrl+C` to stop it.

Check that it is running by opening `http://127.0.0.1:8765/health` or running:

```powershell
Invoke-RestMethod http://127.0.0.1:8765/health
```

## 3. Prepare the ticker list

Create a CSV named for the review, such as `demo_1.csv`, in the repository folder. It needs a ticker column (`SYMBOL` or `symbol`) and a date column (`Date` or `start_date`). Dates may use `YYYY-MM-DD` or the common Excel style `25-Jun-25`.

```csv
SYMBOL,Date
RELIANCE,01-Jan-20
TCS,01-Jun-22
INFY,01-Jan-18
```

The date should be the earliest date you need for that ticker (for example, its first transaction date). If a ticker appears on multiple transaction rows, the command automatically uses its earliest date so the output contains one continuous history for that ticker.

## 4. Create the combined data CSV

Keep the API running in its PowerShell window. In a second PowerShell window, go to the repository folder and run:

```powershell
.venv\Scripts\python export_portfolio.py demo_1.csv
```

The command reads the input CSV, sends the ticker/date list to the API, and creates a combined result under `exports/`. The output name includes the input name and a timestamp, for example `exports/demo_1_data_20261130_143015_123456.csv`. A later review creates a separate file and leaves the earlier result intact.

The output has one row per stock per trading day, from its requested start date through the latest date stored for that stock. It includes the fields listed below. If you want a specific output path, add `--output exports/demo_1.csv` to the command; that exact file will be replaced on later runs.

If the API is not running, the command prints an error telling you how to start it. Unknown symbols and invalid dates are also reported as errors.

## 5. Direct API request (optional)

Send a `POST` request to `http://127.0.0.1:8765/v1/prices` with one symbol and start date for each holding. Dates use `YYYY-MM-DD`.

Example PowerShell request:

```powershell
$body = @{
  stocks = @(
    @{ symbol = "RELIANCE"; start_date = "2020-01-01" }
    @{ symbol = "TCS";      start_date = "2022-06-01" }
  )
} | ConvertTo-Json -Depth 4

Invoke-RestMethod -Method Post `
  -Uri http://127.0.0.1:8765/v1/prices `
  -ContentType "application/json" `
  -Body $body
```

The reviewer can build this JSON request from its transaction list. The API returns one combined response containing one row per stock per trading day, starting at each stock's requested date.

## 6. Response fields

Each row includes:

| Field | Meaning |
|---|---|
| `date` | Trading day (`YYYY-MM-DD`) |
| `symbol` | Current symbol for the security |
| `open`, `high`, `low`, `close` | Adjusted prices |
| `volume` | Adjusted traded share quantity |
| `deliv_qty` | Delivery quantity adjusted by the loader's share factor |
| `deliv_pct` | Delivery percentage from NSE data |

The top-level response also includes `latest_date` (latest date returned) and `row_count`. The API preserves the repository loader's adjustment rules: historical OHLC prices are adjusted, while `volume` and `deliv_qty` are adjusted share quantities. `deliv_pct` is provided as reported. A valid symbol with no rows in the requested date range returns an empty result. Unknown symbols or invalid dates return HTTP 400 with an explanatory `error`.

## Notes

- Submit each symbol only once per request; duplicate symbols are rejected.
- Requests can contain up to 500 symbols and a request body up to 1 MB.
- The API does not expose the database to other computers. The reviewer must run on the same computer or be changed to use an explicitly secured network service.
- If the API returns an internal database error, check the database with `healthcheck.py` and run `sync.py` if it is out of date.
