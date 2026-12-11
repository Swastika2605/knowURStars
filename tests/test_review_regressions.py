"""Regression coverage for storage cleanup and ETL data-quality safeguards."""

from pathlib import Path
import os

import pandas as pd
import pytest

from backend.config import settings
from backend.database import init_databases, warehouse_session
from backend.database_models.pipeline_model import IngestionCheckpoint
from backend.utils.file_utils import cleanup_orphaned_uploads
from data_engineering.ingestion.ingestion_config import CATALOGUE_CONFIGS
from data_engineering.pipelines import gold_pipeline, incremental_etl, silver_pipeline


def test_cleanup_keeps_old_files_referenced_by_observations(tmp_path, monkeypatch):
    uploads = tmp_path / "uploads"
    enhanced = uploads / "enhanced"
    enhanced.mkdir(parents=True)
    monkeypatch.setattr(settings, "UPLOADS_DIR", uploads)

    old_timestamp = 1
    referenced = uploads / "owned.png"
    orphan = uploads / "orphan.png"
    enhanced_referenced = enhanced / "owned-enhanced.png"
    for path in (referenced, orphan, enhanced_referenced):
        path.write_bytes(b"fixture")
        os.utime(path, (old_timestamp, old_timestamp))

    removed = cleanup_orphaned_uploads(
        referenced_paths={"/uploads/owned.png", "/uploads/enhanced/owned-enhanced.png"},
        max_age_hours=24,
    )

    assert removed == 1
    assert referenced.exists()
    assert enhanced_referenced.exists()
    assert not orphan.exists()


def test_silver_quality_failure_does_not_publish_parquet(tmp_path, monkeypatch):
    init_databases()
    frame = pd.DataFrame({"fixture": [1]})
    clean_stats = {
        "input_rows": 1,
        "rejected_missing_id": 0,
        "rejected_invalid_coords": 0,
        "rejected_invalid_mag": 0,
    }
    monkeypatch.setattr(silver_pipeline, "init_databases", lambda: None)
    monkeypatch.setattr(silver_pipeline, "find_latest_bronze_file", lambda *_: Path("fixture.csv"))
    monkeypatch.setattr(silver_pipeline.pd, "read_csv", lambda *_: frame)
    monkeypatch.setattr(silver_pipeline, "validate_raw_schema", lambda *_: {"valid": True})
    monkeypatch.setattr(
        silver_pipeline,
        "clean_catalogue_dataframe",
        lambda *_: (frame, clean_stats),
    )
    monkeypatch.setattr(silver_pipeline, "standardize_catalogue", lambda *args: frame)
    monkeypatch.setattr(silver_pipeline, "propagate_dataframe_to_j2000", lambda data: data)
    monkeypatch.setattr(
        silver_pipeline,
        "deduplicate_within_catalogue",
        lambda data: (data, {"exact_id_duplicates": 0}),
    )
    monkeypatch.setattr(silver_pipeline, "validate_silver_schema", lambda *_: {"valid": True})
    monkeypatch.setattr(
        silver_pipeline,
        "run_silver_quality_checks",
        lambda *_args, **_kwargs: {
            "passed": False,
            "checks": [{"name": "record_count_stability", "passed": False}],
        },
    )
    monkeypatch.setattr(silver_pipeline, "save_quality_report", lambda *_: tmp_path / "quality.json")
    monkeypatch.setattr(
        silver_pipeline,
        "write_silver_parquet",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("failed DQ must not publish")),
    )

    with pytest.raises(ValueError, match="data quality checks failed"):
        silver_pipeline.run_silver_pipeline(["hipparcos"])


def test_incremental_dq_failure_skips_gold_and_checkpoint_update(tmp_path, monkeypatch):
    init_databases()
    catalogue = "hipparcos"
    assert catalogue in CATALOGUE_CONFIGS
    bronze = tmp_path / "fixture.csv"
    bronze.write_text("fixture\n1\n", encoding="utf-8")

    with warehouse_session() as db:
        checkpoint = (
            db.query(IngestionCheckpoint)
            .filter(IngestionCheckpoint.catalogue_code == catalogue)
            .first()
        )
        before = (
            (checkpoint.last_dataset_version, checkpoint.checksum_sha256)
            if checkpoint
            else None
        )

    monkeypatch.setattr(incremental_etl, "init_databases", lambda: None)
    monkeypatch.setattr(incremental_etl, "run_bronze_pipeline", lambda *_args, **_kwargs: {})
    monkeypatch.setattr(incremental_etl, "find_latest_bronze_file", lambda *_: bronze)
    monkeypatch.setattr(incremental_etl, "sha256_file", lambda *_: "new-checksum")
    monkeypatch.setattr(
        incremental_etl,
        "run_silver_pipeline",
        lambda *_, **__: (_ for _ in ()).throw(ValueError("DQ gate stopped run")),
    )
    monkeypatch.setattr(
        incremental_etl,
        "run_gold_pipeline",
        lambda **__: (_ for _ in ()).throw(AssertionError("Gold must not run after failed Silver")),
    )

    with pytest.raises(ValueError, match="DQ gate stopped run"):
        incremental_etl.run_incremental_etl(catalogues=[catalogue], force_download=True)

    with warehouse_session() as db:
        checkpoint = (
            db.query(IngestionCheckpoint)
            .filter(IngestionCheckpoint.catalogue_code == catalogue)
            .first()
        )
        after = (
            (checkpoint.last_dataset_version, checkpoint.checksum_sha256)
            if checkpoint
            else None
        )
    assert after == before


def test_gold_requires_complete_silver_snapshot_before_rebuild(monkeypatch):
    init_databases()
    monkeypatch.setattr(gold_pipeline, "init_databases", lambda: None)
    monkeypatch.setattr(gold_pipeline, "_seed_reference_dimensions", lambda: {})
    monkeypatch.setattr(gold_pipeline, "read_silver_parquet", lambda *_: None)
    monkeypatch.setattr(
        gold_pipeline,
        "write_gold_parquet",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("incomplete Gold must not publish")),
    )

    with pytest.raises(ValueError, match="required Silver snapshots are missing"):
        gold_pipeline.run_gold_pipeline()
