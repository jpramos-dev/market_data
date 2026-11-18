FROM python:3.12-slim

WORKDIR /usr/app

# Instala o Git
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

# Instala dbt Core e o adaptador PostgreSQL
RUN pip install --no-cache-dir \
    "dbt-core==1.12.7" \
    "dbt-postgres==1.11.0"

ENTRYPOINT ["dbt"]