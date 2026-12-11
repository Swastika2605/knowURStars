"""Validated private observing notes and equipment metadata."""

from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class ObservationJournalUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    notes: str = Field(default="", max_length=2000)
    location_label: str = Field(default="", max_length=120)
    latitude_deg: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude_deg: Optional[float] = Field(default=None, ge=-180, le=180)
    equipment: str = Field(default="", max_length=160)
    focal_length_mm: Optional[float] = Field(default=None, gt=0, le=2000)
    exposure_seconds: Optional[float] = Field(default=None, gt=0, le=3600)
    iso: Optional[int] = Field(default=None, ge=1, le=512000)


class ObservationShareCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expires_in_days: int = Field(default=7, ge=1, le=30)
