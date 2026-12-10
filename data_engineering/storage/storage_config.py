"""Storage paths and medallion layer configuration."""

from pathlib import Path
from backend.config import settings


def get_bronze_path(catalogue_code: str, version: str, filename: str) -> Path:
    path = settings.bronze_dir / catalogue_code / version
    path.mkdir(parents=True, exist_ok=True)
    return path / filename


def get_silver_path(catalogue_code: str, version: str, filename: str) -> Path:
    path = settings.silver_dir / catalogue_code / version
    path.mkdir(parents=True, exist_ok=True)
    return path / filename


def get_gold_path(dataset_name: str, version: str, filename: str) -> Path:
    path = settings.gold_dir / dataset_name / version
    path.mkdir(parents=True, exist_ok=True)
    return path / filename
