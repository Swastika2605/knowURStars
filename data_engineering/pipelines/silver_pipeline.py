"""Silver pipeline: cleaning, standardization, J2000 propagation, deduplication, and DQ checks."""

import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from backend.database import init_databases, warehouse_session
from backend.database_models.pipeline_model import FactPipelineRun, IngestionCheckpoint
from data_engineering.ingestion.ingestion_config import CATALOGUE_CONFIGS
from data_engineering.storage.parquet_storage import write_silver_parquet
from data_engineering.storage.raw_storage import find_latest_bronze_file
from data_engineering.transformations.clean_data import clean_catalogue_dataframe
from data_engineering.transformations.coordinate_transform import propagate_dataframe_to_j2000
from data_engineering.transformations.deduplicate_data import deduplicate_within_catalogue
from data_engineering.transformations.standardize_data import standardize_catalogue
from data_engineering.validation.data_quality import run_silver_quality_checks
from data_engineering.validation.schema_validation import validate_raw_schema, validate_silver_schema
from data_engineering.validation.validation_report import save_quality_report


def run_silver_pipeline(
    catalogues: Optional[List[str]] = None,
    initialize_database: bool = True,
) -> Dict[str, Any]:
    """Transform Bronze CSV snapshots into validated, J2000-propagated Silver Parquet datasets."""
    if initialize_database:
        init_databases()
    target_catalogues = catalogues or ["hipparcos", "gaia_dr3", "simbad"]
    results: Dict[str, Any] = {}

    for cat in target_catalogues:
        cfg = CATALOGUE_CONFIGS[cat]
        bronze_file = find_latest_bronze_file(cat, cfg.dataset_version)
        if bronze_file is None:
            continue

        run_uuid = str(uuid.uuid4())
        started = datetime.now(timezone.utc)
        t0 = time.perf_counter()

        with warehouse_session() as db:
            prev_cp = (
                db.query(IngestionCheckpoint)
                .filter(IngestionCheckpoint.catalogue_code == cat)
                .first()
            )
            prev_count = prev_cp.last_record_count if prev_cp else None

            run = FactPipelineRun(
                run_uuid=run_uuid,
                pipeline_name=f"silver_transform_{cat}",
                dag_id="astronomical_etl_dag",
                catalogue_code=cat,
                layer="silver",
                dataset_version=cfg.dataset_version,
                status="running",
                started_at=started,
                execution_engine="pandas_pyarrow",
            )
            db.add(run)
            db.flush()
            run_id = run.run_id

        try:
            raw_df = pd.read_csv(bronze_file)
            raw_schema_res = validate_raw_schema(raw_df, cat)
            if not raw_schema_res["valid"]:
                raise ValueError(f"Raw schema validation failed for {cat}: {raw_schema_res}")

            cleaned_df, clean_stats = clean_catalogue_dataframe(raw_df, cat)
            std_df = standardize_catalogue(cleaned_df, cat, cfg.dataset_version)
            j2000_df = propagate_dataframe_to_j2000(std_df)
            deduped_df, dedup_stats = deduplicate_within_catalogue(j2000_df)

            silver_schema_res = validate_silver_schema(deduped_df)
            if not silver_schema_res["valid"]:
                raise ValueError(f"Silver schema validation failed for {cat}: {silver_schema_res}")

            dq_report = run_silver_quality_checks(
                deduped_df,
                cat,
                cleaning_stats=clean_stats,
                dedup_stats=dedup_stats,
                previous_record_count=prev_count,
            )
            report_path = save_quality_report(run_id, cat, "silver", dq_report)

            if not dq_report["passed"]:
                failed_checks = [
                    check["name"] for check in dq_report.get("checks", [])
                    if not check.get("passed", False)
                ]
                raise ValueError(
                    f"Silver data quality checks failed for {cat}: {', '.join(failed_checks)}. "
                    f"Report: {report_path}"
                )

            parquet_path = write_silver_parquet(deduped_df, cat, cfg.dataset_version)

            elapsed = round(time.perf_counter() - t0, 3)
            rejected_total = (
                clean_stats["rejected_missing_id"]
                + clean_stats["rejected_invalid_coords"]
                + clean_stats["rejected_invalid_mag"]
            )

            with warehouse_session() as db:
                run = db.get(FactPipelineRun, run_id)
                if run:
                    run.status = "success"
                    run.finished_at = datetime.now(timezone.utc)
                    run.duration_seconds = elapsed
                    run.records_ingested = int(clean_stats["input_rows"])
                    run.records_transformed = int(len(deduped_df))
                    run.records_rejected = int(rejected_total)
                    run.duplicates_detected = int(dedup_stats["exact_id_duplicates"])
                    run.metadata_json = json.dumps(
                        {
                            "bronze_file": str(bronze_file),
                            "silver_parquet": str(parquet_path),
                            "quality_report": str(report_path),
                        }
                    )

            results[cat] = {
                "silver_parquet": str(parquet_path),
                "quality_report": dq_report,
                "records_transformed": int(len(deduped_df)),
                "passed": True,
            }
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
