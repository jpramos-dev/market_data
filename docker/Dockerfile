FROM apache/airflow:3.0.2

ARG AIRFLOW_VERSION=3.0.2
ARG PYTHON_VERSION=3.12

COPY requirements.txt /requirements.txt

# The constraints file keeps every dependency compatible with this Airflow release
RUN pip install --no-cache-dir "apache-airflow==${AIRFLOW_VERSION}" -r /requirements.txt \
    --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-${AIRFLOW_VERSION}/constraints-${PYTHON_VERSION}.txt"