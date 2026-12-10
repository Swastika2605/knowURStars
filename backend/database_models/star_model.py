"""Warehouse star dimension, star measurement fact, and cross-match provenance models."""

from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
)

from backend.database import WarehouseBase


class DimStar(WarehouseBase):
    __tablename__ = "dim_star"

    star_id = Column(Integer, primary_key=True, index=True)
    canonical_name = Column(String(128), nullable=True, index=True)
    primary_catalogue = Column(String(32), nullable=False, index=True)
    primary_source_id = Column(String(128), nullable=False, index=True)

    # Preserved original catalogue identifiers (never overwritten or merged blindly)
    gaia_source_id = Column(String(64), nullable=True, index=True)
    hip_id = Column(Integer, nullable=True, index=True)
    simbad_main_id = Column(String(128), nullable=True, index=True)

    # J2000 / ICRS coordinates (epoch-propagated to J2000.0 during Silver/Gold integration)
    ra_deg = Column(Float, nullable=False, index=True)
    dec_deg = Column(Float, nullable=False, index=True)
    coord_epoch = Column(Float, nullable=False, default=2000.0)

    # Astrometry & uncertainties (NULL preserved when unmeasured; never fabricated)
    parallax_mas = Column(Float, nullable=True)
    parallax_error_mas = Column(Float, nullable=True)
    distance_pc = Column(Float, nullable=True)
    distance_ly = Column(Float, nullable=True)
    pmra_mas_yr = Column(Float, nullable=True)
    pmdec_mas_yr = Column(Float, nullable=True)

    # Photometry & astrophysics
    apparent_mag = Column(Float, nullable=True, index=True)
    mag_band = Column(String(16), nullable=True)
    absolute_mag = Column(Float, nullable=True)
    color_index = Column(Float, nullable=True)
    spectral_type = Column(String(32), nullable=True, index=True)
    spectral_class = Column(String(4), nullable=True, index=True)
    teff_k = Column(Float, nullable=True)

    constellation_iau = Column(String(8), nullable=True, index=True)
    is_bright_reference = Column(Boolean, default=False, nullable=False)
    dataset_version = Column(String(64), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        Index("idx_dim_star_ra_dec", "ra_deg", "dec_deg"),
        Index("idx_dim_star_cat_src", "primary_catalogue", "primary_source_id", unique=True),
    )


class FactStarMeasurement(WarehouseBase):
    __tablename__ = "fact_star_measurements"

    measurement_id = Column(Integer, primary_key=True, index=True)
    star_id = Column(Integer, ForeignKey("dim_star.star_id", ondelete="CASCADE"), nullable=False, index=True)
    catalogue_id = Column(Integer, ForeignKey("dim_catalogue.catalogue_id"), nullable=False, index=True)
    source_identifier = Column(String(128), nullable=False)
    ra_deg = Column(Float, nullable=False)
    dec_deg = Column(Float, nullable=False)
    reference_epoch = Column(Float, nullable=False)
    apparent_mag = Column(Float, nullable=True)
    mag_band = Column(String(16), nullable=True)
    parallax_mas = Column(Float, nullable=True)
    parallax_error_mas = Column(Float, nullable=True)
    pmra_mas_yr = Column(Float, nullable=True)
    pmdec_mas_yr = Column(Float, nullable=True)
    spectral_type = Column(String(32), nullable=True)
    ingestion_timestamp = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    dataset_version = Column(String(64), nullable=False)


class StarCrossMatch(WarehouseBase):
    __tablename__ = "star_cross_matches"

    cross_match_id = Column(Integer, primary_key=True, index=True)
    star_id = Column(Integer, ForeignKey("dim_star.star_id", ondelete="CASCADE"), nullable=False, index=True)
    catalogue_a = Column(String(32), nullable=False)
    identifier_a = Column(String(128), nullable=False)
    catalogue_b = Column(String(32), nullable=False)
    identifier_b = Column(String(128), nullable=False)
    angular_separation_arcsec = Column(Float, nullable=False)
    magnitude_diff = Column(Float, nullable=True)
    proper_motion_corrected = Column(Boolean, default=True, nullable=False)
    match_quality_grade = Column(String(16), nullable=False)  # A, B, C, ambiguous
    match_score = Column(Float, nullable=False)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
