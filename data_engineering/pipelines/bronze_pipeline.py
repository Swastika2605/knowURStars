"""Bronze pipeline: raw catalogue extraction and immutable storage."""

import json
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from backend.database import init_databases, warehouse_session
from backend.database_models.pipeline_model import FactPipelineRun
from data_engineering.ingestion.gaia_ingestion import ingest_gaia_dr3
from data_engineering.ingestion.hipparcos_ingestion import ingest_hipparcos
from data_engineering.ingestion.ingestion_config import CATALOGUE_CONFIGS
from data_engineering.ingestion.simbad_ingestion import ingest_simbad


def run_bronze_pipeline(
    catalogues: Optional[List[str]] = None,
    force: bool = False,
    initialize_database: bool = True,
) -> Dict[str, Any]:
    """Ingest raw astronomical catalogues into Bronze CSV storage and log pipeline runs."""
    if initialize_database:
        init_databases()
    target_catalogues = catalogues or ["hipparcos", "gaia_dr3", "simbad"]
    results: Dict[str, Any] = {}

    connectors = {
        "gaia_dr3": ingest_gaia_dr3,
        "hipparcos": ingest_hipparcos,
        "simbad": ingest_simbad,
    }

    for cat in target_catalogues:
        if cat not in connectors:
            raise ValueError(f"Unknown catalogue: {cat}")
        cfg = CATALOGUE_CONFIGS[cat]
        run_uuid = str(uuid.uuid4())
        started = datetime.now(timezone.utc)
        t0 = time.perf_counter()

        with warehouse_session() as db:
            run = FactPipelineRun(
                run_uuid=run_uuid,
                pipeline_name=f"bronze_ingestion_{cat}",
                dag_id="astronomical_ingestion_dag",
                catalogue_code=cat,
                layer="bronze",
                dataset_version=cfg.dataset_version,
                status="running",
                started_at=started,
                execution_engine="httpx_tap",
            )
            db.add(run)
            db.flush()
            run_id = run.run_id

        try:
            meta = connectors[cat](force=force)
            elapsed = round(time.perf_counter() - t0, 3)
            with warehouse_session() as db:
                run = db.get(FactPipelineRun, run_id)
                if run:
                    run.status = "success"
                    run.finished_at = datetime.now(timezone.utc)
                    run.duration_seconds = elapsed
                    run.records_ingested = int(meta.get("record_count", 0))
                    run.metadata_json = json.dumps(meta)
            results[cat] = meta
        except Exception as exc:
            elapsed = round(time.perf_counter() - t0, 3)
            with warehouse_session() as db:
                run = db.get(FactPipelineRun, run_id)
                if run:
                    run.status = "failed"
                    run.finished_at = datetime.now(timezone.utc)
                    run.duration_seconds = elapsed
                    run.error_message = str(exc)
            raise

    return results
