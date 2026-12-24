import subprocess
from datetime import timedelta

import pendulum
from airflow.sdk import dag, task

PROJECT = "/opt/transit"
PYTHON = "/home/airflow/transit-venv/bin/python"
DBT = "/home/airflow/transit-venv/bin/dbt"


@dag(
    dag_id="transitlens_monthly_refresh",
    schedule="0 6 25 * *",
    start_date=pendulum.datetime(
        2026, 12, 1, tz="America/Toronto"
    ),
    catchup=False,
    max_active_runs=1,
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=5)
    },
    tags=["transit", "etl", "analytics"]
)
def transit_pipeline():

    @task
    def extract():
        subprocess.run(
            [PYTHON, "-m", "transit.extract"],
            cwd=PROJECT,
            check=True
        )

    @task
    def load():
        subprocess.run(
            [PYTHON, "-m", "transit.load"],
            cwd=PROJECT,
            check=True
        )

    @task
    def transform():
        subprocess.run(
            [
                DBT, "build",
                "--project-dir", "transform",
                "--profiles-dir", "transform"
            ],
            cwd=PROJECT,
            check=True
        )

    extract() >> load() >> transform()


transit_pipeline()
