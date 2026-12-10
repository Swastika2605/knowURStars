"""Full end-to-end Medallion ETL workflow (Bronze -> Silver -> Gold -> Checkpoints)."""

from datetime import datetime, timezone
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


def run_full_etl(
    catalogues: Optional[List[str]] = None,
    force_download: bool = False,
) -> Dict[str, Any]:
    """Execute complete Bronze -> Silver -> Gold pipeline and update checkpoints."""
    init_databases()
    target_catalogues = catalogues or ["hipparcos", "gaia_dr3", "simbad"]

    bronze = run_bronze_pipeline(target_catalogues, force=force_download)
    silver = run_silver_pipeline(target_catalogues)
    gold = run_gold_pipeline()

    with warehouse_session() as db:
        for cat in target_catalogues:
            cfg = CATALOGUE_CONFIGS[cat]
            bronze_file = find_latest_bronze_file(cat, cfg.dataset_version)
            if bronze_file is None:
                continue
            checksum = sha256_file(Path(bronze_file))
            rec_count = int(silver.get(cat, {}).get("records_transformed", 0))
            cp = (
                db.query(IngestionCheckpoint)
                .filter(IngestionCheckpoint.catalogue_code == cat)
                .first()
            )
            if cp is None:
                db.add(
                    IngestionCheckpoint(
                        catalogue_code=cat,
                        last_dataset_version=cfg.dataset_version,
                        last_ingested_at=datetime.now(timezone.utc),
                        last_record_count=rec_count,
                        bronze_file_path=str(bronze_file),
                        checksum_sha256=checksum,
                    )
                )
            else:
                cp.last_dataset_version = cfg.dataset_version
                cp.last_ingested_at = datetime.now(timezone.utc)
                cp.last_record_count = rec_count
                cp.bronze_file_path = str(bronze_file)
                cp.checksum_sha256 = checksum

    return {
        "mode": "full_etl",
        "bronze": bronze,
        "silver": silver,
        "gold": gold,
    }
