"""Apache Airflow DAG: Automated data quality auditing and report generation."""

from datetime import datetime, timedelta

try:
    from airflow import DAG
    from airflow.operators.python import PythonOperator
except ImportError:
    DAG = None
    PythonOperator = None


def _validate_silver():
    from data_engineering.pipelines.silver_pipeline import run_silver_pipeline
    res = run_silver_pipeline()
    failed = [cat for cat, info in res.items() if not info["quality_report"]["passed"]]
    if failed:
        raise RuntimeError(f"Data quality gate failed for catalogues: {failed}")


if DAG is not None:
    default_args = {
        "owner": "knowurstars-de",
        "retries": 1,
        "retry_delay": timedelta(minutes=2),
    }

    with DAG(
        dag_id="data_quality_dag",
        default_args=default_args,
        description="Validate Silver Parquet datasets and fail explicitly on quality threshold breaches",
        schedule="@daily",
        start_date=datetime(2026, 1, 1),
        catchup=False,
        tags=["knowUR.STARS", "data-quality"],
    ) as dag:
        PythonOperator(task_id="run_silver_quality_gate", python_callable=_validate_silver)
