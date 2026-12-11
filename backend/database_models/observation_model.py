"""User observation operational database model."""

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

from backend.database import AppBase


class UserObservation(AppBase):
    __tablename__ = "user_observations"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    guest_session_hash = Column(String(64), nullable=True, index=True)
    image_filename = Column(String(255), nullable=False)
    image_path = Column(String(512), nullable=False)
    enhanced_image_path = Column(String(512), nullable=True)
    upload_timestamp = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )
    quality_score = Column(Float, nullable=True)
    quality_verdict = Column(String(32), nullable=True)
    quality_report_json = Column(Text, nullable=True)
    enhancement_applied = Column(Boolean, default=False, nullable=False)
    enhancement_metadata_json = Column(Text, nullable=True)
    detected_stars_count = Column(Integer, default=0, nullable=False)
    detected_stars_json = Column(Text, nullable=True)
    identified_constellation_iau = Column(String(16), nullable=True, index=True)
    identified_constellation_name = Column(String(128), nullable=True)
    star_detection_confidence = Column(Float, nullable=True)
    constellation_match_confidence = Column(Float, nullable=True)
    plate_solution_json = Column(Text, nullable=True)
    match_summary_json = Column(Text, nullable=True)
    processing_status = Column(String(32), default="uploaded", nullable=False, index=True)
    notes = Column(Text, nullable=True)
    journal_json = Column(Text, nullable=True)
