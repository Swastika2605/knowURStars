"""Warehouse pipeline execution, data quality, identification analytics, and checkpoint models."""

from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)

from backend.database import WarehouseBase


class FactPipelineRun(WarehouseBase):
    __tablename__ = "fact_pipeline_runs"

    run_id = Column(Integer, primary_key=True, index=True)
    run_uuid = Column(String(64), unique=True, nullable=False, index=True)
    pipeline_name = Column(String(128), nullable=False, index=True)
    dag_id = Column(String(128), nullable=True)
    catalogue_code = Column(String(32), nullable=False, index=True)
    layer = Column(String(16), nullable=False)  # bronze, silver, gold, full_etl
    dataset_version = Column(String(64), nullable=False)
    status = Column(String(32), nullable=False, index=True)  # running, success, failed, partial
    started_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )
    finished_at = Column(DateTime(timezone=True), nullable=True)
    duration_seconds = Column(Float, nullable=True)
    records_ingested = Column(Integer, default=0, nullable=False)
    records_transformed = Column(Integer, default=0, nullable=False)
    records_rejected = Column(Integer, default=0, nullable=False)
    duplicates_detected = Column(Integer, default=0, nullable=False)
    execution_engine = Column(String(32), default="pandas", nullable=False)
    error_message = Column(Text, nullable=True)
    metadata_json = Column(Text, nullable=True)


class FactDataQuality(WarehouseBase):
    __tablename__ = "fact_data_quality"

    quality_id = Column(Integer, primary_key=True, index=True)
    run_id = Column(
        Integer,
        ForeignKey("fact_pipeline_runs.run_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    catalogue_code = Column(String(32), nullable=False, index=True)
    layer = Column(String(16), nullable=False)
    checked_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    total_records = Column(Integer, nullable=False)
    valid_records = Column(Integer, nullable=False)
    rejected_records = Column(Integer, nullable=False)
    duplicate_records = Column(Integer, nullable=False)
    null_parallax_count = Column(Integer, default=0, nullable=False)
    null_spectral_count = Column(Integer, default=0, nullable=False)
    invalid_coord_count = Column(Integer, default=0, nullable=False)
    invalid_mag_count = Column(Integer, default=0, nullable=False)
    passed = Column(Boolean, nullable=False)
    report_path = Column(String(512), nullable=True)
    checks_detail_json = Column(Text, nullable=True)


class FactIdentificationResult(WarehouseBase):
    __tablename__ = "fact_identification_results"

    ident_id = Column(Integer, primary_key=True, index=True)
    observation_id = Column(Integer, nullable=True, index=True)
    date_key = Column(Integer, nullable=True, index=True)
    source_mode = Column(String(16), nullable=False, default="upload")  # upload or live
    identified_constellation_iau = Column(String(8), nullable=True, index=True)
    success = Column(Boolean, nullable=False, index=True)
    detected_stars_count = Column(Integer, default=0, nullable=False)
    matched_stars_count = Column(Integer, default=0, nullable=False)
    image_quality_score = Column(Float, nullable=True)
    image_quality_verdict = Column(String(32), nullable=True)
    primary_quality_issue = Column(String(64), nullable=True)
    star_detection_confidence = Column(Float, nullable=True)
    constellation_match_confidence = Column(Float, nullable=True)
    processing_ms = Column(Float, nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )


class IngestionCheckpoint(WarehouseBase):
    __tablename__ = "ingestion_checkpoints"

    checkpoint_id = Column(Integer, primary_key=True, index=True)
    catalogue_code = Column(String(32), unique=True, nullable=False, index=True)
    last_dataset_version = Column(String(64), nullable=False)
    last_ingested_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    last_record_count = Column(Integer, default=0, nullable=False)
    last_max_source_id = Column(String(128), nullable=True)
    bronze_file_path = Column(String(512), nullable=True)
    checksum_sha256 = Column(String(64), nullable=True)
