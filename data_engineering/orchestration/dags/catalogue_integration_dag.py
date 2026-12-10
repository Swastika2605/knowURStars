"""Apache Airflow DAG: Cross-catalogue integration & Spark sky-tile aggregation."""

from datetime import datetime, timedelta

try:
    from airflow import DAG
    from airflow.operators.python import PythonOperator
except ImportError:
    DAG = None
    PythonOperator = None


def _integrate():
    from data_engineering.pipelines.gold_pipeline import run_gold_pipeline
    run_gold_pipeline()


def _build_sky_tiles():
    from backend.config import settings
    from data_engineering.spark.catalogue_processing import compute_sky_tile_density_spark
    gold_pq = settings.gold_dir / "stars_integrated" / "gold_integrated_v1" / "curated.parquet"
    if gold_pq.exists():
        compute_sky_tile_density_spark(str(gold_pq))


if DAG is not None:
    default_args = {
        "owner": "knowurstars-de",
        "retries": 2,
        "retry_delay": timedelta(minutes=5),
    }

    with DAG(
        dag_id="catalogue_integration_dag",
        default_args=default_args,
        description="Cross-identify Gaia DR3, Hipparcos, and SIMBAD and build sky-tile analytics",
        schedule="@weekly",
        start_date=datetime(2026, 1, 1),
        catchup=False,
        tags=["knowUR.STARS", "gold", "integration"],
    ) as dag:
        t_integrate = PythonOperator(task_id="cross_match_catalogues", python_callable=_integrate)
        t_tiles = PythonOperator(task_id="compute_sky_tile_density", python_callable=_build_sky_tiles)

        t_integrate >> t_tiles
