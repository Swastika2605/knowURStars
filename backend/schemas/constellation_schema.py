"""Constellation identification and explorer schemas."""

from typing import List, Optional, Tuple
from pydantic import BaseModel, Field


class ConstellationLineOverlay(BaseModel):
    from_x: float
    from_y: float
    to_x: float
    to_y: float
    from_name: str
    to_name: str
    from_hip: int
    to_hip: int
    both_matched: bool = True


class MatchedStarPair(BaseModel):
    detection_id: int
    pixel_x: float
    pixel_y: float
    hip_id: int
    star_name: str
    ra_deg: float
    dec_deg: float
    apparent_mag: float
    residual_px: float


class ConstellationCandidateMatch(BaseModel):
    iau_code: str
    name: str
    english_meaning: Optional[str] = None
    matched_star_count: int
    total_pattern_stars: int
    mean_residual_px: float
    estimated_fov_deg: Optional[float] = None
    rotation_deg: Optional[float] = None
    constellation_match_confidence: float = Field(..., ge=0.0, le=1.0)
    matched_stars: List[MatchedStarPair] = []
    overlay_lines: List[ConstellationLineOverlay] = []


class IdentificationResponse(BaseModel):
    observation_id: int
    image_quality_score: float
    star_detection_confidence: float
    constellation_match_confidence: float
    identified: bool
    primary_match: Optional[ConstellationCandidateMatch] = None
    alternative_matches: List[ConstellationCandidateMatch] = []
    plate_solution: Optional[dict] = None
    uncertainty_note: str


class ConstellationDetail(BaseModel):
    iau_code: str
    name: str
    latin_genitive: Optional[str] = None
    english_meaning: Optional[str] = None
    hemisphere: Optional[str] = None
    area_sq_deg: Optional[float] = None
    best_month: Optional[str] = None
    center_ra_deg: Optional[float] = None
    center_dec_deg: Optional[float] = None
    mythology_summary: Optional[str] = None
    key_stars: List[dict] = []
    lines: List[Tuple[int, int]] = []
