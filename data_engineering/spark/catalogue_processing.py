"""Large-scale catalogue aggregation workloads (magnitude histograms, sky density tiles)."""

from typing import Any, Dict
import pandas as pd

from data_engineering.spark.spark_config import create_spark_session, is_pyspark_available


def compute_sky_tile_density_spark(parquet_path: str, tile_deg: float = 15.0) -> Dict[str, Any]:
    """Aggregate star density into RA/Dec sky tiles using PySpark when available, else Pandas."""
    if is_pyspark_available():
        from pyspark.sql import functions as F

        spark = create_spark_session("knowUR.STARS-SkyTiles")
        try:
            df = spark.read.parquet(parquet_path)
            tiles = (
                df.withColumn("ra_tile", (F.floor(F.col("ra_deg") / tile_deg) * tile_deg))
                .withColumn("dec_tile", (F.floor(F.col("dec_deg") / tile_deg) * tile_deg))
                .groupBy("ra_tile", "dec_tile")
                .agg(F.count("*").alias("star_count"), F.avg("apparent_mag").alias("mean_mag"))
            )
            rows = [r.asDict() for r in tiles.collect()]
            return {"engine": "pyspark", "tile_count": len(rows), "tiles": rows}
        finally:
            spark.stop()

    df = pd.read_parquet(parquet_path)
    if df.empty:
        return {"engine": "pandas", "tile_count": 0, "tiles": []}
    df = df.copy()
    df["ra_tile"] = (df["ra_deg"] // tile_deg) * tile_deg
    df["dec_tile"] = (df["dec_deg"] // tile_deg) * tile_deg
    grouped = (
        df.groupby(["ra_tile", "dec_tile"], as_index=False)
        .agg(star_count=("ra_deg", "count"), mean_mag=("apparent_mag", "mean"))
    )
    return {
        "engine": "pandas",
        "tile_count": int(len(grouped)),
        "tiles": grouped.to_dict(orient="records"),
    }
