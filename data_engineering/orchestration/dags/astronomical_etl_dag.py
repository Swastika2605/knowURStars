"""Apache Airflow DAG: Daily incremental ETL (Bronze -> Silver -> Gold)."""

from datetime import datetime, timedelta

try:
    from airflow import DAG
    from airflow.operators.python import PythonOperator
except ImportError:
    DAG = None
    PythonOperator = None


def _run_bronze():
    from data_engineering.pipelines.bronze_pipeline import run_bronze_pipeline
    run_bronze_pipeline(force=False)


def _run_silver():
    from data_engineering.pipelines.silver_pipeline import run_silver_pipeline
    run_silver_pipeline()


def _run_gold():
    from data_engineering.pipelines.gold_pipeline import run_gold_pipeline
    run_gold_pipeline()


if DAG is not None:
    default_args = {
        "owner": "knowurstars-de",
        "depends_on_past": False,
        "retries": 2,
        "retry_delay": timedelta(minutes=3),
    }

    with DAG(
        dag_id="astronomical_etl_dag",
        default_args=default_args,
        description="Medallion ETL workflow transforming raw astronomical catalogues into Gold warehouse",
        schedule="@daily",
        start_date=datetime(2026, 1, 1),
        catchup=False,
        tags=["knowUR.STARS", "etl", "medallion"],
    ) as dag:
        bronze_task = PythonOperator(task_id="extract_bronze_catalogues", python_callable=_run_bronze)
        silver_task = PythonOperator(task_id="transform_silver_parquet", python_callable=_run_silver)
        gold_task = PythonOperator(task_id="load_gold_warehouse", python_callable=_run_gold)

        bronze_task >> silver_task >> gold_task
