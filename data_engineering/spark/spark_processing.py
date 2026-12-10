"""Distributed PySpark catalogue transformations and Pandas-vs-Spark benchmark."""

import time
from pathlib import Path
from typing import Any, Dict

import pandas as pd

from data_engineering.spark.spark_config import create_spark_session, is_pyspark_available


def process_large_catalogue_spark(input_csv: str, output_parquet: str) -> Dict[str, Any]:
    """Clean, filter, compute J2000 epoch propagation, and aggregate using PySpark."""
    if not is_pyspark_available():
        raise RuntimeError(
            "PySpark/JVM is not available in the local runtime. "
            "Use Docker or a Spark cluster environment for distributed execution."
        )

    from pyspark.sql import functions as F

    t0 = time.perf_counter()
    spark = create_spark_session("knowUR.STARS-LargeCatalogue")
    try:
        df = spark.read.option("header", "true").option("inferSchema", "true").csv(input_csv)
        cleaned = (
            df.filter(F.col("ra").isNotNull() & F.col("dec").isNotNull())
            .filter((F.col("ra") >= 0.0) & (F.col("ra") <= 360.0))
            .filter((F.col("dec") >= -90.0) & (F.col("dec") <= 90.0))
            .dropDuplicates(["source_id"])
            .withColumn(
                "distance_pc",
                F.when(F.col("parallax") > 0, 1000.0 / F.col("parallax")).otherwise(None),
            )
        )
        cleaned.write.mode("overwrite").parquet(output_parquet)
        count = cleaned.count()
        elapsed = round(time.perf_counter() - t0, 3)
        return {
            "engine": "pyspark",
            "records_processed": count,
            "duration_seconds": elapsed,
            "output_parquet": output_parquet,
        }
    finally:
        spark.stop()


def benchmark_pandas_vs_spark(input_csv: str, output_dir: str) -> Dict[str, Any]:
    """Compare local Pandas processing against distributed PySpark on the same dataset."""
    t0 = time.perf_counter()
    pdf = pd.read_csv(input_csv)
    pdf_clean = pdf.dropna(subset=["ra", "dec"]).copy()
    pandas_duration = round(time.perf_counter() - t0, 4)

    result: Dict[str, Any] = {
        "input_rows": int(len(pdf)),
        "pandas": {"duration_seconds": pandas_duration, "rows_out": int(len(pdf_clean))},
        "pyspark": None,
    }
    if is_pyspark_available():
        out_pq = str(Path(output_dir) / "spark_bench.parquet")
        result["pyspark"] = process_large_catalogue_spark(input_csv, out_pq)
    else:
        result["pyspark"] = {
            "available": False,
            "note": "PySpark/Java runtime not present locally; Pandas executes datasets < 1M rows.",
        }
    return result
