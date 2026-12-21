
import os

import pandas as pd
import streamlit as st
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError


@st.cache_resource
def get_engine():
    required_vars = [
        "DB_HOST",
        "DB_NAME",
        "DB_USER",
        "DB_PASSWORD",
    ]

    missing_vars = [
        var for var in required_vars if not os.getenv(var)
    ]

    if missing_vars:
        raise RuntimeError(
            f"Missing database environment variables: {', '.join(missing_vars)}"
        )

    database_url = URL.create(
        drivername="postgresql+psycopg2",
        username=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        host=os.getenv("DB_HOST"),
        port=int(os.getenv("DB_PORT", "5432")),
        database=os.getenv("DB_NAME"),
    )

    return create_engine(
        database_url,
        pool_pre_ping=True,
    )


def load_market_data(query, params=None):
    try:
        engine = get_engine()

        with engine.connect() as connection:
            return pd.read_sql(
                text(query),
                connection,
                params=params,
            )

    except SQLAlchemyError:
        st.error("Não foi possível consultar o banco de dados.")
        return pd.DataFrame()


def check_database_connection():
    try:
        engine = get_engine()

        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return True

    except (SQLAlchemyError, RuntimeError):
        return False
