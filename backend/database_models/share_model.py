"""Revocable public links for sanitized observation reports."""

from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String

from backend.database import AppBase


class ObservationShareLink(AppBase):
    __tablename__ = "observation_share_links"

    id = Column(Integer, primary_key=True, index=True)
    observation_id = Column(
        Integer,
        ForeignKey("user_observations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token_hash = Column(String(64), unique=True, nullable=False, index=True)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
