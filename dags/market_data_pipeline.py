"""Market data pipeline.

Collects Brazilian macro indicators (Selic, IPCA, USD/BRL) from the Central Bank
SGS API and B3 stock quotes from Brapi, and loads both into PostgreSQL.

Requires:
    - Airflow connection ``market_data_postgres``
    - Airflow Variable ``brapi_token``
"""

import logging
import os
from datetime import datetime, timedelta

import pandas as pd
import requests
from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.providers.common.sql.operators.sql import SQLExecuteQueryOperator
from airflow.providers.postgres.hooks.postgres import PostgresHook
from airflow.sdk import Variable

log = logging.getLogger(__name__)

POSTGRES_CONN_ID = "market_data_postgres"

# BCB SGS series: 11 = Selic daily rate (% per day), 433 = IPCA (% monthly), 1 = USD/BRL (sell)
INDICATORS = {
    "selic": 11,
    "ipca": 433,
    "dolar": 1,
}

STOCKS = ["WEGE3", "PETR4", "ITUB4", "BPAC11", "CMIG4"]


def get_bcb_indicators_data(num_records, ti):
    """Fetch the latest `num_records` values of each BCB series and push them to XCom."""
    all_records = []

    for indicator_name, code in INDICATORS.items():
        url = f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados/ultimos/{num_records}?formato=json"

        response = requests.get(url, timeout=30)
        log.info("Fetched %s: status %s", indicator_name, response.status_code)

        if response.status_code == 200:
            data = response.json()
            log.info("Received %d records for %s", len(data), indicator_name)

            for item in data:
                all_records.append({
                    "indicator": indicator_name,
                    "date": item["data"],
                    "value": item["valor"],
                })
        else:
            log.warning("Failed to fetch %s: status %s", indicator_name, response.status_code)

    df = pd.DataFrame(all_records)

    if df.empty:
        raise ValueError("No data returned by BCB")

    # XCom needs JSON-serializable values, so dates travel as ISO strings
    df["date"] = pd.to_datetime(df["date"], format="%d/%m/%Y").dt.strftime("%Y-%m-%d")
    df["value"] = pd.to_numeric(df["value"], errors="coerce")

    df = df.dropna(subset=["date", "value"])
    df = df.drop_duplicates(subset=["indicator", "date"])

    log.info("Collected %d indicator records", len(df))
    ti.xcom_push(key="indicators_data", value=df.to_dict("records"))


def get_brapi_stocks_data(ti):
    """Fetch the latest quote of each ticker from Brapi and push them to XCom."""
    all_records = []

    brapi_token = Variable.get("brapi_token")
    headers = {"Authorization": f"Bearer {brapi_token}"}

    for ticker in STOCKS:
        # Free plan allows a single ticker per request
        url = f"https://brapi.dev/api/quote/{ticker}"

        response = requests.get(url, headers=headers, timeout=30)
        log.info("Fetched %s: status %s", ticker, response.status_code)

        if response.status_code == 200:
            results = response.json().get("results", [])

            if not results:
                log.warning("No results returned for %s", ticker)
                continue

            item = results[0]

            # Fall back to today if the quote has no timestamp
            market_time = item.get("regularMarketTime")
            if isinstance(market_time, str) and len(market_time) >= 10:
                trade_date = market_time[:10]
            else:
                trade_date = datetime.now().strftime("%Y-%m-%d")

            all_records.append({
                "symbol": item.get("symbol", ticker),
                "trade_date": trade_date,
                "price": item.get("regularMarketPrice"),
                "change_percent": item.get("regularMarketChangePercent"),
                "volume": item.get("regularMarketVolume"),
            })
        else:
            log.warning(
                "Failed to fetch %s: status %s - response: %s",
                ticker,
                response.status_code,
                response.text[:300],
            )

    df = pd.DataFrame(all_records)

    if df.empty:
        raise ValueError("No quotes returned by Brapi")

    df["trade_date"] = pd.to_datetime(df["trade_date"]).dt.strftime("%Y-%m-%d")
    for col in ["price", "change_percent", "volume"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(subset=["price"])
    df = df.drop_duplicates(subset=["symbol", "trade_date"])

    # Postgres rejects NaN in BIGINT columns, so use None (NULL)
    df = df.astype(object).where(df.notna(), None)

    log.info("Collected %d stock quotes", len(df))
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
    """Upsert the stock quotes pulled from XCom; reruns are idempotent thanks to ON CONFLICT."""
    stocks_data = ti.xcom_pull(key="stocks_data", task_ids="fetch_stocks_data")
    if not stocks_data:
        raise ValueError("No stocks data found")

    postgres_hook = PostgresHook(postgres_conn_id=POSTGRES_CONN_ID)
    insert_query = """
    INSERT INTO stocks (symbol, trade_date, price, change_percent, volume)
    VALUES (%s, %s, %s, %s, %s)
    ON CONFLICT (symbol, trade_date) DO UPDATE SET
        price = EXCLUDED.price,
        change_percent = EXCLUDED.change_percent,
        volume = EXCLUDED.volume
    """
    for record in stocks_data:
        postgres_hook.run(
            insert_query,
            parameters=(
                record["symbol"],
                record["trade_date"],
                record["price"],
                record["change_percent"],
                int(record["volume"]) if record["volume"] is not None else None,
            ),
        )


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
    description="Daily ETL: BCB macro indicators and B3 quotes (Brapi) into PostgreSQL",
    schedule=timedelta(days=1),
    template_searchpath=[os.path.join(os.path.dirname(__file__), "sql")],
)

fetch_indicators_task = PythonOperator(
    task_id="fetch_indicators_data",
    python_callable=get_bcb_indicators_data,
    op_args=[20],  # BCB SGS accepts at most 20 values per request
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
            price NUMERIC,
            change_percent NUMERIC,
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

create_views_task = SQLExecuteQueryOperator(
    task_id="create_views",
    conn_id=POSTGRES_CONN_ID,
    sql="vw_market_daily.sql",
    dag=dag,
)

# Extract in parallel, make sure the tables exist, load in parallel, then build the views
[fetch_indicators_task, fetch_stocks_task] >> create_table_task
create_table_task >> [insert_indicators_task, insert_stocks_task]
[insert_indicators_task, insert_stocks_task] >> create_views_task