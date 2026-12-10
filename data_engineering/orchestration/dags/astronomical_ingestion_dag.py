"""Apache Airflow DAG: Weekly astronomical catalogue ingestion (Bronze layer)."""

from datetime import datetime, timedelta

try:
    from airflow import DAG
    from airflow.operators.python import PythonOperator
except ImportError:  # Allow importing module outside Airflow runtime for inspection/testing
    DAG = None
    PythonOperator = None


def _ingest_hipparcos():
    from data_engineering.pipelines.bronze_pipeline import run_bronze_pipeline
    run_bronze_pipeline(["hipparcos"], force=False)


def _ingest_gaia():
    from data_engineering.pipelines.bronze_pipeline import run_bronze_pipeline
    run_bronze_pipeline(["gaia_dr3"], force=False)


def _ingest_simbad():
    from data_engineering.pipelines.bronze_pipeline import run_bronze_pipeline
    run_bronze_pipeline(["simbad"], force=False)


if DAG is not None:
    default_args = {
        "owner": "knowurstars-de",
        "depends_on_past": False,
        "retries": 3,
        "retry_delay": timedelta(minutes=5),
        "execution_timeout": timedelta(minutes=30),
    }

    with DAG(
        dag_id="astronomical_ingestion_dag",
        default_args=default_args,
        description="Extract Hipparcos, Gaia DR3, and SIMBAD datasets via TAP into Bronze layer",
        schedule="@weekly",
        start_date=datetime(2026, 1, 1),
        catchup=False,
        tags=["knowUR.STARS", "bronze", "ingestion"],
    ) as dag:
        t_hip = PythonOperator(task_id="ingest_hipparcos_bronze", python_callable=_ingest_hipparcos)
        t_gaia = PythonOperator(task_id="ingest_gaia_dr3_bronze", python_callable=_ingest_gaia)
        t_sim = PythonOperator(task_id="ingest_simbad_bronze", python_callable=_ingest_simbad)

        [t_hip, t_gaia, t_sim]
