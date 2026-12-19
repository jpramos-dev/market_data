"""Market data pipeline.

Collects Brazilian macro indicators (Selic, IPCA, USD/BRL) from the Central Bank
SGS API and B3 daily stock prices from Brapi, and loads both into PostgreSQL.

Requires:
    - Airflow connection ``market_data_postgres``
    - Airflow Variable ``brapi_token``
"""

import logging
import os
from datetime import datetime, timedelta, timezone

import pandas as pd
import requests
from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.providers.common.sql.operators.sql import SQLExecuteQueryOperator
from airflow.providers.postgres.hooks.postgres import PostgresHook
from airflow.sdk import Variable
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from airflow.providers.docker.operators.docker import DockerOperator
from docker.types import Mount

log = logging.getLogger(__name__)

POSTGRES_CONN_ID = "market_data_postgres"

# BCB SGS series: 11 = Selic daily rate (% per day), 433 = IPCA (% monthly), 1 = USD/BRL (sell)
INDICATORS = {
    "selic": 11,
    "ipca": 433,
    "dolar": 1,
}

STOCKS = ["WEGE3", "PETR4", "ITUB4", "BPAC11", "CMIG4"]

# Rolling window refetched on every run: the first run backfills history and later runs heal gaps
STOCKS_HISTORY_RANGE = "3mo"


def build_session():
    """Return a requests session that retries transient failures with exponential backoff."""
    retry = Retry(
        total=3,
        backoff_factor=2,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
        raise_on_status=False,  # hand the last response back so callers can log its status
    )
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry))
    return session



def get_bcb_indicators_data(history_months, ti):
    """Fetch historical BCB indicators and push them to XCom."""

    all_records = []
    session = build_session()

    end_date = datetime.now(timezone.utc).date()
    start_date = (
        pd.Timestamp(end_date) - pd.DateOffset(months=history_months)
    ).date()

    start_date_str = start_date.strftime("%d/%m/%Y")
    end_date_str = end_date.strftime("%d/%m/%Y")

    for indicator_name, code in INDICATORS.items():

        url = (
            f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados"
        )

        params = {
            "formato": "json",
            "dataInicial": start_date_str,
            "dataFinal": end_date_str,
        }

        try:
            response = session.get(
                url,
                params=params,
                timeout=(10, 60),
            )

        except requests.RequestException as exc:
            log.warning("Failed to fetch %s: %s", indicator_name, exc)
            continue

        log.info(
            "Fetched %s: status %s",
            indicator_name,
            response.status_code,
        )

        if response.status_code != 200:
            log.warning(
                "Failed to fetch %s: status %s",
                indicator_name,
                response.status_code,
            )
            continue

        data = response.json()

        log.info(
            "Received %d records for %s",
            len(data),
            indicator_name,
        )

        for item in data:
            all_records.append({
                "indicator": indicator_name,
                "date": item["data"],
                "value": item["valor"],
            })

    df = pd.DataFrame(all_records)

    if df.empty:
        raise ValueError("No data returned by BCB")

    df["date"] = (
        pd.to_datetime(df["date"], format="%d/%m/%Y")
        .dt.strftime("%Y-%m-%d")
    )

    df["value"] = pd.to_numeric(df["value"], errors="coerce")

    df = df.dropna(subset=["date", "value"])

    df = df.drop_duplicates(
        subset=["indicator", "date"],
        keep="last",
    )

    missing = sorted(set(INDICATORS) - set(df["indicator"]))

    if missing:
        raise ValueError(
            f"No data returned for indicators: {', '.join(missing)}"
        )

    log.info("Collected %d indicator records", len(df))

    ti.xcom_push(
        key="indicators_data",
        value=df.to_dict("records"),
    )

def get_brapi_stocks_data(ti):
    """Fetch the daily candles of each ticker from Brapi and push them to XCom."""
    all_records = []

    brapi_token = Variable.get("brapi_token")
    headers = {"Authorization": f"Bearer {brapi_token}"}
    params = {"range": STOCKS_HISTORY_RANGE, "interval": "1d"}
    session = build_session()

    for ticker in STOCKS:
        # Free plan allows a single ticker per request
        url = f"https://brapi.dev/api/quote/{ticker}"

        try:
            response = session.get(url, headers=headers, params=params, timeout=(10, 30))
        except requests.RequestException as exc:
            log.warning("Failed to fetch %s: %s", ticker, exc)
            continue

        log.info("Fetched %s: status %s", ticker, response.status_code)

        if response.status_code != 200:
            log.warning(
                "Failed to fetch %s: status %s - response: %s",
                ticker,
                response.status_code,
                response.text[:300],
            )
            continue

        results = response.json().get("results", [])
        if not results:
            log.warning("No results returned for %s", ticker)
            continue

        candles = results[0].get("historicalDataPrice") or []
        log.info("Received %d candles for %s", len(candles), ticker)

        for candle in candles:
            timestamp = candle.get("date")
            if timestamp is None:
                continue

            # Brapi stamps each candle at midnight Brasilia time (03:00 UTC),
            # so the UTC date is the trading date
            trade_date = datetime.fromtimestamp(timestamp, tz=timezone.utc).date().isoformat()

            all_records.append({
                "symbol": results[0].get("symbol", ticker),
                "trade_date": trade_date,
                "open": candle.get("open"),
                "high": candle.get("high"),
                "low": candle.get("low"),
                "close": candle.get("close"),
                "adjusted_close": candle.get("adjustedClose"),
                "volume": candle.get("volume"),
            })

    df = pd.DataFrame(all_records)

    if df.empty:
        raise ValueError("No quotes returned by Brapi")

    for col in ["open", "high", "low", "close", "adjusted_close", "volume"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(subset=["close"])
    df = df.drop_duplicates(subset=["symbol", "trade_date"], keep="last")

    # Postgres rejects NaN in BIGINT columns, so use None (NULL)
    df = df.astype(object).where(df.notna(), None)

    log.info("Collected %d daily prices", len(df))
    ti.xcom_push(key="stocks_data", value=df.to_dict("records"))


def insert_indicators_data_into_postgres(ti):
    """Upsert the indicators pulled from XCom; reruns are idempotent thanks to ON CONFLICT."""
    indicators_data = ti.xcom_pull(key="indicators_data", task_ids="fetch_indicators_data")
    if not indicators_data:
        raise ValueError("No indicators data found")

    postgres_hook = PostgresHook(postgres_conn_id=POSTGRES_CONN_ID)
    insert_query = """
    INSERT INTO indicators (indicator, date, value)
    VALUES (%s, %s, %s)
    ON CONFLICT (indicator, date) DO UPDATE SET value = EXCLUDED.value
    """
    for record in indicators_data:
        postgres_hook.run(
            insert_query,
            parameters=(record["indicator"], record["date"], record["value"]),
        )


def insert_stocks_data_into_postgres(ti):
    """Upsert the daily prices pulled from XCom; reruns are idempotent thanks to ON CONFLICT."""
    stocks_data = ti.xcom_pull(key="stocks_data", task_ids="fetch_stocks_data")
    if not stocks_data:
        raise ValueError("No stocks data found")

    insert_query = """
    INSERT INTO stocks (symbol, trade_date, open, high, low, close, adjusted_close, volume)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
    ON CONFLICT (symbol, trade_date) DO UPDATE SET
        open = EXCLUDED.open,
        high = EXCLUDED.high,
        low = EXCLUDED.low,
        close = EXCLUDED.close,
        adjusted_close = EXCLUDED.adjusted_close,
        volume = EXCLUDED.volume
    """
    rows = [
        (
            record["symbol"],
            record["trade_date"],
            record["open"],
            record["high"],
            record["low"],
            record["close"],
            record["adjusted_close"],
            int(record["volume"]) if record["volume"] is not None else None,
        )
        for record in stocks_data
    ]

    # One connection and one transaction for the whole batch
    postgres_hook = PostgresHook(postgres_conn_id=POSTGRES_CONN_ID)
    conn = postgres_hook.get_conn()
    try:
        with conn, conn.cursor() as cursor:
            cursor.executemany(insert_query, rows)
    finally:
        conn.close()


default_args = {
    "owner": "airflow",
    "depends_on_past": False,
    "start_date": datetime(2024, 6, 20),
    "retries": 1,
    "retry_delay": timedelta(minutes=5),
}

dag = DAG(
    "market_data_pipeline",
    default_args=default_args,
    description="Daily ETL: BCB macro indicators and B3 daily prices (Brapi) into PostgreSQL",
    # Weekdays at 21:00 UTC (18:00 in Brasilia), after the B3 session has closed
    schedule="0 21 * * 1-5",
    catchup=False,
    max_active_runs=1,
    tags=["finance", "b3", "bcb"],
    template_searchpath=[os.path.join(os.path.dirname(__file__), "sql")],
)


fetch_indicators_task = PythonOperator(
    task_id="fetch_indicators_data",
    python_callable=get_bcb_indicators_data,
    op_args=[6],  # Fetch the last 6 months of BCB indicators
    dag=dag,
)


fetch_stocks_task = PythonOperator(
    task_id="fetch_stocks_data",
    python_callable=get_brapi_stocks_data,
    dag=dag,
)

create_table_task = SQLExecuteQueryOperator(
    task_id="create_table",
    conn_id=POSTGRES_CONN_ID,
    sql=[
        """
        CREATE TABLE IF NOT EXISTS indicators (
            id SERIAL PRIMARY KEY,
            indicator TEXT NOT NULL,
            date DATE NOT NULL,
            value NUMERIC NOT NULL,
            UNIQUE (indicator, date)
        );
        """,
        """
        CREATE TABLE IF NOT EXISTS stocks (
            id SERIAL PRIMARY KEY,
            symbol TEXT NOT NULL,
            trade_date DATE NOT NULL,
            open NUMERIC,
            high NUMERIC,
            low NUMERIC,
            close NUMERIC NOT NULL,
            adjusted_close NUMERIC,
            volume BIGINT,
            UNIQUE (symbol, trade_date)
        );
        """,
    ],
    dag=dag,
)

insert_indicators_task = PythonOperator(
    task_id="insert_indicators_data",
    python_callable=insert_indicators_data_into_postgres,
    dag=dag,
)

insert_stocks_task = PythonOperator(
    task_id="insert_stocks_data",
    python_callable=insert_stocks_data_into_postgres,
    dag=dag,
)

dbt_run_task = DockerOperator(
    task_id="dbt_run",
    image="market-data-dbt:1.11.0",
    command="run",
    docker_url="tcp://docker-socket-proxy:2375",
    network_mode="market_data_default",
    working_dir="/usr/app",
    mounts=[
        Mount(
            source=os.environ["DBT_PROJECT_HOST_PATH"],
            target="/usr/app",
            type="bind",
        ),
        Mount(
            source=os.environ["DBT_PROFILES_HOST_PATH"],
            target="/root/.dbt",
            type="bind",
        ),
    ],
    environment={
        "DBT_PROFILES_DIR": "/root/.dbt",
        "DBT_HOST": os.environ["DBT_HOST"],
        "DBT_PORT": os.environ["DBT_PORT"],
        "DBT_USER": os.environ["DBT_USER"],
        "DBT_DBNAME": os.environ["DBT_DBNAME"],
        "DBT_SCHEMA": os.environ["DBT_SCHEMA"],
    },
    private_environment={
    "DBT_PASSWORD": os.environ["DBT_PASSWORD"],
},
    mount_tmp_dir=False,
    auto_remove="success",
    dag=dag,
)

dbt_test_task = DockerOperator(
    task_id="dbt_test",
    image="market-data-dbt:1.11.0",
    command="test",
    docker_url="tcp://docker-socket-proxy:2375",
    network_mode="market_data_default",
    working_dir="/usr/app",
    mounts=[
        Mount(
            source=os.environ["DBT_PROJECT_HOST_PATH"],
            target="/usr/app",
            type="bind",
        ),
        Mount(
            source=os.environ["DBT_PROFILES_HOST_PATH"],
            target="/root/.dbt",
            type="bind",
        ),
    ],
    environment={
        "DBT_PROFILES_DIR": "/root/.dbt",
        "DBT_HOST": os.environ["DBT_HOST"],
        "DBT_PORT": os.environ["DBT_PORT"],
        "DBT_USER": os.environ["DBT_USER"],
        "DBT_DBNAME": os.environ["DBT_DBNAME"],
        "DBT_SCHEMA": os.environ["DBT_SCHEMA"],
    },
    private_environment={
    "DBT_PASSWORD": os.environ["DBT_PASSWORD"],
},
    mount_tmp_dir=False,
    auto_remove="success",
    dag=dag,
)

# Extract in parallel, create tables, load data, then build and test dbt models
[fetch_indicators_task, fetch_stocks_task] >> create_table_task
create_table_task >> [insert_indicators_task, insert_stocks_task]
[insert_indicators_task, insert_stocks_task] >> dbt_run_task >> dbt_test_task