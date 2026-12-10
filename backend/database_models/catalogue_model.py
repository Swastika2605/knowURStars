"""Warehouse dimension models for catalogues, data sources, constellations, and dates."""

from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Float, Integer, String, Text

from backend.database import WarehouseBase


class DimCatalogue(WarehouseBase):
    __tablename__ = "dim_catalogue"

    catalogue_id = Column(Integer, primary_key=True, index=True)
    catalogue_code = Column(String(32), unique=True, nullable=False, index=True)
    catalogue_name = Column(String(128), nullable=False)
    data_release = Column(String(64), nullable=False)
    reference_epoch = Column(Float, nullable=True)
    attribution = Column(Text, nullable=True)
    license_info = Column(String(128), nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class DimDataSource(WarehouseBase):
    __tablename__ = "dim_data_source"

    source_id = Column(Integer, primary_key=True, index=True)
    source_code = Column(String(64), unique=True, nullable=False, index=True)
    endpoint_url = Column(String(512), nullable=False)
    protocol = Column(String(32), nullable=False, default="TAP/ADQL")
    rate_limit_rpm = Column(Integer, nullable=True)
    description = Column(Text, nullable=True)


class DimConstellation(WarehouseBase):
    __tablename__ = "dim_constellation"

    constellation_id = Column(Integer, primary_key=True, index=True)
    iau_code = Column(String(8), unique=True, nullable=False, index=True)
    name = Column(String(64), nullable=False, index=True)
    latin_genitive = Column(String(64), nullable=True)
    english_meaning = Column(String(128), nullable=True)
    hemisphere = Column(String(32), nullable=True)
    area_sq_deg = Column(Float, nullable=True)
    best_month = Column(String(32), nullable=True)
    center_ra_deg = Column(Float, nullable=True)
    center_dec_deg = Column(Float, nullable=True)
    mythology_summary = Column(Text, nullable=True)


class DimObservationDate(WarehouseBase):
    __tablename__ = "dim_observation_date"

    date_key = Column(Integer, primary_key=True)  # YYYYMMDD
    full_date = Column(String(10), unique=True, nullable=False)
    year = Column(Integer, nullable=False)
    month = Column(Integer, nullable=False)
    day = Column(Integer, nullable=False)
    quarter = Column(Integer, nullable=False)
