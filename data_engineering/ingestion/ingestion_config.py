"""Configuration for astronomical catalogue ingestion pipelines."""

from dataclasses import dataclass
from typing import Dict

from backend.config import settings


@dataclass(frozen=True)
class CatalogueIngestionConfig:
    catalogue_code: str
    tap_url: str
    dataset_version: str
    reference_epoch: float
    batch_size: int
    max_retries: int
    backoff_seconds: float
    min_interval_seconds: float  # rate-limit politeness
    default_mag_limit: float


CATALOGUE_CONFIGS: Dict[str, CatalogueIngestionConfig] = {
    "gaia_dr3": CatalogueIngestionConfig(
        catalogue_code="gaia_dr3",
        tap_url=settings.GAIA_TAP_URL,
        dataset_version="gaia_dr3_bright_v1",
        reference_epoch=2016.0,
        batch_size=2000,
        max_retries=3,
        backoff_seconds=2.0,
        min_interval_seconds=2.0,
        default_mag_limit=7.5,
    ),
    "hipparcos": CatalogueIngestionConfig(
        catalogue_code="hipparcos",
        tap_url=settings.VIZIER_TAP_URL,
        dataset_version="hipparcos_i239_bright_v1",
        reference_epoch=1991.25,
        batch_size=2500,
        max_retries=3,
        backoff_seconds=2.0,
        min_interval_seconds=2.0,
        default_mag_limit=6.5,
    ),
    "simbad": CatalogueIngestionConfig(
        catalogue_code="simbad",
        tap_url=settings.SIMBAD_TAP_URL,
        dataset_version="simbad_bright_v1",
        reference_epoch=2000.0,
        batch_size=1500,
        max_retries=3,
        backoff_seconds=2.0,
        min_interval_seconds=3.0,
        default_mag_limit=5.5,
    ),
}
