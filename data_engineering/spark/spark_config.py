"""PySpark session configuration and runtime availability detector."""

from typing import Optional
from backend.config import settings


def is_pyspark_available() -> bool:
    """Return True only if both pyspark and a working JVM are available."""
    try:
        import pyspark  # noqa: F401
        import shutil
        return shutil.which("java") is not None
    except ImportError:
        return False


def create_spark_session(app_name: str = "knowUR.STARS-ETL"):
    """Create a SparkSession configured for Parquet analytics."""
    from pyspark.sql import SparkSession

    return (
        SparkSession.builder.appName(app_name)
        .master(settings.SPARK_MASTER)
        .config("spark.sql.parquet.compression.codec", "snappy")
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )
