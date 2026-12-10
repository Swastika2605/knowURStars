-- Fact Tables for knowUR.STARS Data Warehouse

CREATE TABLE IF NOT EXISTS fact_star_measurements (
    measurement_id SERIAL PRIMARY KEY,
    star_id INTEGER NOT NULL REFERENCES dim_star(star_id) ON DELETE CASCADE,
    catalogue_id INTEGER NOT NULL REFERENCES dim_catalogue(catalogue_id),
    source_identifier VARCHAR(128) NOT NULL,
    ra_deg DOUBLE PRECISION NOT NULL,
    dec_deg DOUBLE PRECISION NOT NULL,
    reference_epoch DOUBLE PRECISION NOT NULL,
    apparent_mag DOUBLE PRECISION,
    mag_band VARCHAR(16),
    parallax_mas DOUBLE PRECISION,
    parallax_error_mas DOUBLE PRECISION,
    pmra_mas_yr DOUBLE PRECISION,
    pmdec_mas_yr DOUBLE PRECISION,
    spectral_type VARCHAR(32),
    ingestion_timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    dataset_version VARCHAR(64) NOT NULL
);

CREATE TABLE IF NOT EXISTS star_cross_matches (
    cross_match_id SERIAL PRIMARY KEY,
    star_id INTEGER NOT NULL REFERENCES dim_star(star_id) ON DELETE CASCADE,
    catalogue_a VARCHAR(32) NOT NULL,
    identifier_a VARCHAR(128) NOT NULL,
    catalogue_b VARCHAR(32) NOT NULL,
    identifier_b VARCHAR(128) NOT NULL,
    angular_separation_arcsec DOUBLE PRECISION NOT NULL,
    magnitude_diff DOUBLE PRECISION,
    proper_motion_corrected BOOLEAN NOT NULL DEFAULT TRUE,
    match_quality_grade VARCHAR(16) NOT NULL,
    match_score DOUBLE PRECISION NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS fact_pipeline_runs (
    run_id SERIAL PRIMARY KEY,
    run_uuid VARCHAR(64) UNIQUE NOT NULL,
    pipeline_name VARCHAR(128) NOT NULL,
    dag_id VARCHAR(128),
    catalogue_code VARCHAR(32) NOT NULL,
    layer VARCHAR(16) NOT NULL,
    dataset_version VARCHAR(64) NOT NULL,
    status VARCHAR(32) NOT NULL,
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at TIMESTAMPTZ,
    duration_seconds DOUBLE PRECISION,
    records_ingested INTEGER NOT NULL DEFAULT 0,
    records_transformed INTEGER NOT NULL DEFAULT 0,
    records_rejected INTEGER NOT NULL DEFAULT 0,
    duplicates_detected INTEGER NOT NULL DEFAULT 0,
    execution_engine VARCHAR(32) NOT NULL DEFAULT 'pandas',
    error_message TEXT,
    metadata_json TEXT
);

CREATE TABLE IF NOT EXISTS fact_data_quality (
    quality_id SERIAL PRIMARY KEY,
    run_id INTEGER NOT NULL REFERENCES fact_pipeline_runs(run_id) ON DELETE CASCADE,
    catalogue_code VARCHAR(32) NOT NULL,
    layer VARCHAR(16) NOT NULL,
    checked_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    total_records INTEGER NOT NULL,
    valid_records INTEGER NOT NULL,
    rejected_records INTEGER NOT NULL,
    duplicate_records INTEGER NOT NULL,
    null_parallax_count INTEGER NOT NULL DEFAULT 0,
    null_spectral_count INTEGER NOT NULL DEFAULT 0,
    invalid_coord_count INTEGER NOT NULL DEFAULT 0,
    invalid_mag_count INTEGER NOT NULL DEFAULT 0,
    passed BOOLEAN NOT NULL,
    report_path VARCHAR(512),
    checks_detail_json TEXT
);

CREATE TABLE IF NOT EXISTS fact_identification_results (
    ident_id SERIAL PRIMARY KEY,
    observation_id INTEGER,
    date_key INTEGER REFERENCES dim_observation_date(date_key),
    source_mode VARCHAR(16) NOT NULL DEFAULT 'upload',
    identified_constellation_iau VARCHAR(8),
    success BOOLEAN NOT NULL,
    detected_stars_count INTEGER NOT NULL DEFAULT 0,
    matched_stars_count INTEGER NOT NULL DEFAULT 0,
    image_quality_score DOUBLE PRECISION,
    image_quality_verdict VARCHAR(32),
    primary_quality_issue VARCHAR(64),
    star_detection_confidence DOUBLE PRECISION,
    constellation_match_confidence DOUBLE PRECISION,
    processing_ms DOUBLE PRECISION,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ingestion_checkpoints (
    checkpoint_id SERIAL PRIMARY KEY,
    catalogue_code VARCHAR(32) UNIQUE NOT NULL,
    last_dataset_version VARCHAR(64) NOT NULL,
    last_ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_record_count INTEGER NOT NULL DEFAULT 0,
    last_max_source_id VARCHAR(128),
    bronze_file_path VARCHAR(512),
    checksum_sha256 VARCHAR(64)
);
