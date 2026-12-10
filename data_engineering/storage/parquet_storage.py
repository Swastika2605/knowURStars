"""Parquet storage manager for Silver and Gold analytical datasets."""

from pathlib import Path
from typing import Optional
import pandas as pd

from data_engineering.storage.storage_config import get_gold_path, get_silver_path


def write_silver_parquet(
    df: pd.DataFrame, catalogue_code: str, dataset_version: str, filename: str = "cleaned.parquet"
) -> Path:
    path = get_silver_path(catalogue_code, dataset_version, filename)
    df.to_parquet(path, index=False, engine="pyarrow", compression="snappy")
    return path


def read_silver_parquet(
    catalogue_code: str, dataset_version: str, filename: str = "cleaned.parquet"
) -> Optional[pd.DataFrame]:
    path = get_silver_path(catalogue_code, dataset_version, filename)
    if not path.exists():
        return None
    return pd.read_parquet(path, engine="pyarrow")


def write_gold_parquet(
    df: pd.DataFrame, dataset_name: str, dataset_version: str, filename: str = "curated.parquet"
) -> Path:
    path = get_gold_path(dataset_name, dataset_version, filename)
    df.to_parquet(path, index=False, engine="pyarrow", compression="snappy")
    return path


def read_gold_parquet(
    dataset_name: str, dataset_version: str, filename: str = "curated.parquet"
) -> Optional[pd.DataFrame]:
    path = get_gold_path(dataset_name, dataset_version, filename)
    if not path.exists():
        return None
    return pd.read_parquet(path, engine="pyarrow")
