-- Dimension Tables for knowUR.STARS Data Warehouse

CREATE TABLE IF NOT EXISTS dim_catalogue (
    catalogue_id SERIAL PRIMARY KEY,
    catalogue_code VARCHAR(32) UNIQUE NOT NULL,
    catalogue_name VARCHAR(128) NOT NULL,
    data_release VARCHAR(64) NOT NULL,
    reference_epoch DOUBLE PRECISION,
    attribution TEXT,
    license_info VARCHAR(128),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS dim_data_source (
    source_id SERIAL PRIMARY KEY,
    source_code VARCHAR(64) UNIQUE NOT NULL,
    endpoint_url VARCHAR(512) NOT NULL,
    protocol VARCHAR(32) NOT NULL DEFAULT 'TAP/ADQL',
    rate_limit_rpm INTEGER,
    description TEXT
);

CREATE TABLE IF NOT EXISTS dim_constellation (
    constellation_id SERIAL PRIMARY KEY,
    iau_code VARCHAR(8) UNIQUE NOT NULL,
    name VARCHAR(64) NOT NULL,
    latin_genitive VARCHAR(64),
    english_meaning VARCHAR(128),
    hemisphere VARCHAR(32),
    area_sq_deg DOUBLE PRECISION,
    best_month VARCHAR(32),
    center_ra_deg DOUBLE PRECISION,
    center_dec_deg DOUBLE PRECISION,
    mythology_summary TEXT
);

CREATE TABLE IF NOT EXISTS dim_observation_date (
    date_key INTEGER PRIMARY KEY,
    full_date VARCHAR(10) UNIQUE NOT NULL,
    year INTEGER NOT NULL,
    month INTEGER NOT NULL,
    day INTEGER NOT NULL,
    quarter INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_star (
    star_id SERIAL PRIMARY KEY,
    canonical_name VARCHAR(128),
    primary_catalogue VARCHAR(32) NOT NULL,
    primary_source_id VARCHAR(128) NOT NULL,
    gaia_source_id VARCHAR(64),
    hip_id INTEGER,
    simbad_main_id VARCHAR(128),
    ra_deg DOUBLE PRECISION NOT NULL CHECK (ra_deg >= 0 AND ra_deg < 360),
    dec_deg DOUBLE PRECISION NOT NULL CHECK (dec_deg >= -90 AND dec_deg <= 90),
    coord_epoch DOUBLE PRECISION NOT NULL DEFAULT 2000.0,
    sky_point GEOGRAPHY(POINT, 4326),
    parallax_mas DOUBLE PRECISION,
    parallax_error_mas DOUBLE PRECISION,
    distance_pc DOUBLE PRECISION,
    distance_ly DOUBLE PRECISION,
    pmra_mas_yr DOUBLE PRECISION,
    pmdec_mas_yr DOUBLE PRECISION,
    apparent_mag DOUBLE PRECISION,
    mag_band VARCHAR(16),
    absolute_mag DOUBLE PRECISION,
    color_index DOUBLE PRECISION,
    spectral_type VARCHAR(32),
    spectral_class VARCHAR(4),
    teff_k DOUBLE PRECISION,
    constellation_iau VARCHAR(8),
    is_bright_reference BOOLEAN NOT NULL DEFAULT FALSE,
    dataset_version VARCHAR(64) NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (primary_catalogue, primary_source_id)
);

CREATE INDEX IF NOT EXISTS idx_dim_star_ra_dec ON dim_star (ra_deg, dec_deg);
CREATE INDEX IF NOT EXISTS idx_dim_star_mag ON dim_star (apparent_mag);
CREATE INDEX IF NOT EXISTS idx_dim_star_hip ON dim_star (hip_id);
CREATE INDEX IF NOT EXISTS idx_dim_star_sky_gist ON dim_star USING GIST (sky_point);
