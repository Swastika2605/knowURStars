"""Incremental ETL runner with checkpoint comparison and idempotent updates."""

from datetime import datetime, timezone
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.database import init_databases, warehouse_session
from backend.database_models.pipeline_model import IngestionCheckpoint
from backend.utils.file_utils import sha256_file
from data_engineering.ingestion.ingestion_config import CATALOGUE_CONFIGS
from data_engineering.pipelines.bronze_pipeline import run_bronze_pipeline
from data_engineering.pipelines.gold_pipeline import run_gold_pipeline
from data_engineering.pipelines.silver_pipeline import run_silver_pipeline
from data_engineering.storage.raw_storage import find_latest_bronze_file

logger = logging.getLogger(__name__)


def run_incremental_etl(
    catalogues: Optional[List[str]] = None,
    force_download: bool = False,
    initialize_database: bool = True,
) -> Dict[str, Any]:
    """Execute incremental ETL: only re-process catalogues whose version or checksum changed."""
    if initialize_database:
        logger.info("Incremental ETL initializing database schema")
        init_databases()
    target_catalogues = catalogues or ["hipparcos", "gaia_dr3", "simbad"]

    bronze_results = run_bronze_pipeline(
        target_catalogues, force=force_download, initialize_database=False
    )
    changed_catalogues: List[str] = []
    skipped_catalogues: List[str] = []

    with warehouse_session() as db:
        for cat in target_catalogues:
            cfg = CATALOGUE_CONFIGS[cat]
            bronze_file = find_latest_bronze_file(cat, cfg.dataset_version)
            if bronze_file is None:
                continue
            checksum = sha256_file(Path(bronze_file))
            cp = (
                db.query(IngestionCheckpoint)
                .filter(IngestionCheckpoint.catalogue_code == cat)
                .first()
            )
            if (
                not force_download
                and cp is not None
                and cp.last_dataset_version == cfg.dataset_version
                and cp.checksum_sha256 == checksum
            ):
                skipped_catalogues.append(cat)
            else:
                changed_catalogues.append(cat)

    silver_results: Dict[str, Any] = {}
    gold_results: Dict[str, Any] = {}

    if changed_catalogues:
        logger.info("Incremental ETL processing changed catalogues: %s", changed_catalogues)
        silver_results = run_silver_pipeline(
            changed_catalogues, initialize_database=False
        )
        gold_results = run_gold_pipeline(initialize_database=False)

        with warehouse_session() as db:
            for cat in changed_catalogues:
                cfg = CATALOGUE_CONFIGS[cat]
                bronze_file = find_latest_bronze_file(cat, cfg.dataset_version)
                if bronze_file is None:
                    continue
                checksum = sha256_file(Path(bronze_file))
                rec_count = int(silver_results.get(cat, {}).get("records_transformed", 0))
                cp = (
                    db.query(IngestionCheckpoint)
                    .filter(IngestionCheckpoint.catalogue_code == cat)
                    .first()
                )
                if cp is None:
                    cp = IngestionCheckpoint(
                        catalogue_code=cat,
                        last_dataset_version=cfg.dataset_version,
                        last_ingested_at=datetime.now(timezone.utc),
                        last_record_count=rec_count,
                        bronze_file_path=str(bronze_file),
                        checksum_sha256=checksum,
                    )
                    db.add(cp)
                else:
                    cp.last_dataset_version = cfg.dataset_version
                    cp.last_ingested_at = datetime.now(timezone.utc)
                    cp.last_record_count = rec_count
                    cp.bronze_file_path = str(bronze_file)
                    cp.checksum_sha256 = checksum

    logger.info("Incremental ETL completed successfully")
    return {
        "mode": "incremental",
        "changed_catalogues": changed_catalogues,
        "skipped_unchanged_catalogues": skipped_catalogues,
        "bronze": bronze_results,
        "silver": silver_results,
        "gold": gold_results,
    }
