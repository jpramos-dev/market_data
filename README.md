# Market Data — Brazilian Stocks & Macroeconomic Indicators Pipeline

**English** · [Português](README.pt-BR.md)

An end-to-end data engineering project that automatically collects Brazilian
stock prices and macroeconomic indicators, stores them in PostgreSQL,
transforms them with dbt, and serves the result in a Streamlit dashboard —
all orchestrated by Apache Airflow and running locally with Docker Compose.

> **Engineering highlights:** scheduled orchestration with retries ·
> idempotent upserts · dbt transformations with **12 data-quality tests** as a
> pipeline gate · least-privilege, read-only dashboard access · one-command
> local stack with Docker Compose.

![Market Data dashboard — Overview](docs/screenshots/overview.png)

## The problem

Analyzing Brazilian stocks in context means joining data that lives in
different places, arrives at different frequencies, and is usually collected
by hand:

- **Stock prices** come from the B3 exchange (daily OHLCV per ticker).
- **Macroeconomic context** — Selic interest rate, IPCA inflation and the
  USD/BRL exchange rate — comes from the Central Bank of Brazil (BCB), with
  daily series for Selic/USD-BRL but a monthly series for IPCA.
- Re-running a manual collection easily creates **duplicates**, and a failed
  request silently leaves **gaps** in the history.
- Raw prices alone don't answer the interesting questions: What was the
  daily return? How does the stock compare with the Selic rate or the dollar
  on that same trading day? What are its 7- and 20-day moving averages?

This project solves that by automating the whole flow: scheduled extraction
from both APIs, idempotent loading into a warehouse, tested transformations
that align stocks and macro indicators by trading day, and a dashboard to
explore the result.

## What it does

- Collects **Selic, IPCA and USD/BRL** from the BCB SGS API (last 6 months on
  every run, so gaps heal themselves).
- Collects **daily OHLCV** for five B3 tickers — `WEGE3`, `PETR4`, `ITUB4`,
  `BPAC11`, `CMIG4` — from the Brapi API (rolling 3-month window).
- Loads everything into **PostgreSQL** with upserts (`ON CONFLICT`), so
  rerunning the pipeline never duplicates rows.
- Builds the analytical view **`market_daily_dbt`** with dbt: daily return,
  annualized Selic, USD/BRL, latest IPCA, and 7/20-trading-day moving
  averages, aligned to each trading day.
- Validates the data with **12 dbt data tests** on every run — see
  [Data transformation & quality with dbt](#data-transformation--quality-with-dbt).
- Presents the data in a **Streamlit** dashboard with three pages: Overview,
  Stocks and Economic Indicators.
- Runs on a schedule: **weekdays at 21:00 UTC (18:00 in Brasília)**, after
  the B3 session closes.

## Architecture

![Architecture diagram](docs/assets/architecture.png)

```text
BCB SGS API ──┐
              ├──> Airflow DAG ──> PostgreSQL warehouse ──> Streamlit (read-only)
Brapi API ────┘        │                    ▲  │
                       └── dbt run/test ────┘  └── raw tables → market_daily_dbt view
                           (DockerOperator)        (transformation inside the warehouse)
```

Pipeline steps (`market_data_pipeline` DAG):

1. `fetch_indicators_data` and `fetch_stocks_data` run **in parallel**,
   with HTTP retries and exponential backoff for transient failures
   (429/5xx).
2. `create_table` ensures the `indicators` and `stocks` tables exist, with
   unique keys on `(indicator, date)` and `(symbol, trade_date)`.
3. `insert_indicators_data` and `insert_stocks_data` upsert the batch —
   reruns update existing rows instead of duplicating them.
4. `dbt_run` builds the `market_daily_dbt` view in a dedicated container.
5. `dbt_test` runs the data-quality tests; a failure fails the DAG run.

Design choices worth noting:

- **Two PostgreSQL databases**: one for Airflow metadata, one for the
  project warehouse, so pipeline state never mixes with analytical data.
- **Rolling re-fetch windows** (6 months of indicators, 3 months of prices)
  make every run self-healing: a missed day is backfilled by the next run.
- **As-of joins** in dbt attach the most recent Selic, USD/BRL and IPCA
  values known on each trading day, which handles weekends, holidays and
  IPCA's monthly frequency.
- **Least-privilege dashboard**: Streamlit connects as `streamlit_reader`,
  a read-only role created by `scripts/init_warehouse.sql`.
- **Local-only exposure**: Airflow, Streamlit and the warehouse ports are
  bound to `127.0.0.1`.

## Data transformation & quality with dbt

dbt is the contract layer between raw ingestion and the dashboard. The raw
tables are declared as dbt **sources** (`dbt/models/sources.yml`), and a
single mart model, `market_daily_dbt`, produces the analytical view the
dashboard reads — so lineage from source table to dashboard metric is
explicit and documented in `schema.yml`.

**Transformation logic** (`dbt/models/marts/market_daily_dbt.sql`):

- **Grain:** exactly one row per ticker per trading day.
- **Daily return** from `adjusted_close` with a `LAG` window function, so
  splits/dividends don't distort performance.
- **Moving averages (7/20 trading days)** that stay `NULL` until the full
  window exists — no misleading averages from partial windows.
- **As-of joins** attach the latest Selic and USD/BRL (within 7 days) and the
  latest IPCA (within 62 days) known on each trading day, correctly handling
  weekends, holidays and IPCA's monthly frequency.
- **Annualized Selic** compounded over 252 business days.
- **Materialized as a view** with `SELECT` granted to `streamlit_reader` in
  `dbt_project.yml`, so the dashboard's read-only access survives rebuilds.

**Quality gate:** every DAG run ends with `dbt test`. The project ships
**12 data tests**:

| Layer | Tests | What they protect |
|---|---|---|
| Sources (`sources.yml`) | 6 `not_null` | Raw keys and values (`symbol`, `trade_date`, `close`, `indicator`, `date`, `value`) are never missing |
| Model (`schema.yml`) | 3 `not_null` | The analytical view always has ticker, trading day and closing price |
| Singular tests (`dbt/tests/`) | 3 uniqueness | No duplicated `(symbol, trade_date)` or `(indicator, date)` in raw tables or in the view |

If any test fails, the DAG run fails loudly instead of silently serving bad
data. This is a second line of defense: the warehouse unique constraints and
idempotent upserts prevent duplicates at load time, and dbt verifies the
contract after transformation. You can run the same checks manually with the
`dbt test` command in [Getting started](#getting-started).

## Tech stack

| Layer | Technology |
|---|---|
| Orchestration | Apache Airflow 3.0.2 (LocalExecutor) |
| Extraction | Python, pandas, requests |
| Warehouse | PostgreSQL 16 |
| Transformation | dbt Core + dbt-postgres |
| Dashboard | Streamlit + Plotly |
| Infrastructure | Docker & Docker Compose |

## Dashboard

### Overview

Consolidated view of asset performance, price performance and daily returns
for the selected period and tickers.

![Overview page](docs/screenshots/overview.png)

### Stocks

Individual or comparative analysis: latest price, period return, price
history, daily returns, trading volume and historical quotes.

![Stocks page](docs/screenshots/stocks.png)

### Economic Indicators

Historical trends for Selic, IPCA and USD/BRL, with filters and a data table.

![Economic Indicators page](docs/screenshots/economic-indicators.png)

## Data model

**Raw tables** (loaded by Airflow):

| Table | Grain | Key columns |
|---|---|---|
| `indicators` | one row per indicator per date | `indicator`, `date`, `value` |
| `stocks` | one row per ticker per trading day | `symbol`, `trade_date`, `open`, `high`, `low`, `close`, `adjusted_close`, `volume` |

**Analytical view** (built by dbt): `market_daily_dbt` — one row per ticker
per trading day, enriched with `daily_return_pct`, `selic_daily_pct`,
`selic_annual_pct`, `dolar`, `ipca_month_pct`, `ipca_ref_date`, `ma_7` and
`ma_20`.

## Getting started

### Prerequisites

- [Docker](https://docs.docker.com/get-docker/) with Docker Compose v2
  (Docker Desktop on Windows/macOS, or Docker Engine on Linux)
- Git
- A free Brapi account and API token — create the account and get your key
  at <https://brapi.dev/>

### 1. Clone the repository

Keep the folder named `market_data`: the DAG expects the Compose network
`market_data_default`.

```bash
git clone https://github.com/jpramos-dev/market_data.git
cd market_data
```

### 2. Create your `.env`

```bash
cp .env.example .env        # Linux/macOS/WSL
```

```powershell
Copy-Item .env.example .env # Windows PowerShell
```

Then edit `.env` and set at least:

| Variable | What to put |
|---|---|
| `_AIRFLOW_WWW_USER_PASSWORD` | Password for the Airflow UI user (`airflow`) |
| `WAREHOUSE_PASSWORD` | Warehouse password (letters and digits only) |
| `STREAMLIT_DB_PASSWORD` | Password for the read-only dashboard user |
| `BRAPI_TOKEN` | Your Brapi API token (create an account and get a key at <https://brapi.dev/>) |
| `DBT_PROJECT_HOST_PATH` | **Absolute** path to the `dbt` folder on your machine |
| `DBT_PROFILES_HOST_PATH` | **Absolute** path to the `.dbt` folder on your machine |

Path examples: `C:/path/to/market_data/dbt` on Windows,
`/path/to/market_data/dbt` on Linux/WSL. On Linux/WSL, also set
`AIRFLOW_UID` to your user id (`id -u`).

> Never commit your real `.env` — it is already listed in `.gitignore`.

### 3. Create the dbt profile

The `.dbt` folder is intentionally not versioned. Create
`.dbt/profiles.yml` with:

```yaml
market_data:
  target: dev
  outputs:
    dev:
      type: postgres
      host: "{{ env_var('DBT_HOST') }}"
      port: "{{ env_var('DBT_PORT') | int }}"
      user: "{{ env_var('DBT_USER') }}"
      password: "{{ env_var('DBT_PASSWORD') }}"
      dbname: "{{ env_var('DBT_DBNAME') }}"
      schema: "{{ env_var('DBT_SCHEMA') }}"
      threads: 4
```

### 4. Build and start the stack

```bash
docker compose -p market_data up -d --build
docker compose -p market_data --profile tools build dbt
```

The second command builds the dbt image (`market-data-dbt:1.11.0`) that the
DAG launches through the DockerOperator.

### 5. Run the pipeline once

Open the Airflow UI at <http://localhost:8080> (user `airflow`, password from
your `.env`), open the `market_data_pipeline` DAG and trigger it manually.
The first run backfills 6 months of indicators and 3 months of stock prices,
then builds and tests the dbt model. After that, it runs automatically on
weekdays at 21:00 UTC.

### 6. Open the dashboard

Go to <http://localhost:8501>. Until the first DAG run finishes, the pages
warn that no data is available yet — that is expected.

### Verify the data (optional)

```bash
docker compose -p market_data exec warehouse \
  psql -U warehouse -d market_data \
  -c "SELECT COUNT(*) FROM stocks;" \
  -c "SELECT COUNT(*) FROM indicators;" \
  -c "SELECT * FROM market_daily_dbt ORDER BY trade_date DESC LIMIT 5;"
```

### Run dbt manually (optional)

```bash
docker compose -p market_data --profile tools run --rm dbt run
docker compose -p market_data --profile tools run --rm dbt test
```

### Stop the stack

```bash
docker compose -p market_data down      # keeps the data volumes
docker compose -p market_data down -v   # also deletes all collected data
```

## Project structure

```text
market_data/
├── dags/
│   └── market_data_pipeline.py   # Airflow DAG: extract, load, dbt run/test
├── dbt/
│   ├── models/
│   │   ├── sources.yml           # raw tables + source tests
│   │   └── marts/
│   │       ├── market_daily_dbt.sql
│   │       └── schema.yml
│   └── tests/                    # uniqueness tests
├── docker/                       # Airflow image (providers, pandas)
├── scripts/
│   └── init_warehouse.sql        # read-only Streamlit role
├── streamlit/
│   ├── app.py
│   ├── pages/                    # Overview, Stocks, Economic Indicators
│   ├── config/theme.py
│   └── database/connection.py
├── docs/
│   ├── assets/architecture.png
│   └── screenshots/
├── docker-compose.yaml
└── .env.example
```

## Customizing

- **Tickers**: edit `STOCKS` in `dags/market_data_pipeline.py`. Note that
  Brapi's free plan allows one ticker per request, so each extra ticker adds
  one API call per run.
- **Indicators**: edit `INDICATORS` with other BCB SGS series codes.
- **Schedule**: change the DAG `schedule` cron expression.
- **History windows**: `STOCKS_HISTORY_RANGE` (Brapi range) and the
  `op_args=[6]` months passed to the BCB extraction.

## Limitations & next steps

- Local, single-machine setup (LocalExecutor) — designed for development and
  portfolio purposes, not production scale.
- Five hard-coded tickers and rolling windows instead of a full historical
  backfill.
- Daily granularity only; no intraday data.
- Possible evolutions: CI with DAG/dbt tests, a staging layer in dbt,
  data-quality checks with elementary or Soda, alerting on DAG failure, and
  deployment to a cloud orchestrator.

## Author

Built by [João Pedro Ramos](https://github.com/jpramos-dev) as a hands-on
data engineering project: orchestration, idempotent ingestion, warehouse
modeling with dbt, data-quality tests and data visualization.
