"""Star detection and catalogued star schemas."""

from typing import List, Optional
from pydantic import BaseModel, Field


class DetectedStar(BaseModel):
    detection_id: int
    x: float
    y: float
    flux: float
    peak_intensity: float
    snr: float
    fwhm_px: float
    roundness: float
    estimated_rel_mag: float
    is_enhancement_artifact_risk: bool = False
    confirmed_catalogue_star_id: Optional[int] = None
    confirmed_name: Optional[str] = None
    confirmed_hip_id: Optional[int] = None
    confirmed_gaia_source_id: Optional[str] = None
    ra_deg: Optional[float] = None
    dec_deg: Optional[float] = None
    apparent_mag: Optional[float] = None
    constellation_iau: Optional[str] = None


class StarDetectionResponse(BaseModel):
    observation_id: int
    image_source: str  # original or enhanced
    total_candidates: int
    filtered_detections: int
    confirmed_matches: int
    star_detection_confidence: float = Field(..., ge=0.0, le=1.0)
    stars: List[DetectedStar]


class CataloguedStarSummary(BaseModel):
    star_id: int
    canonical_name: Optional[str] = None
    primary_catalogue: str
    primary_source_id: str
    gaia_source_id: Optional[str] = None
    hip_id: Optional[int] = None
    simbad_main_id: Optional[str] = None
    ra_deg: float
    dec_deg: float
    apparent_mag: Optional[float] = None
    distance_pc: Optional[float] = None
    distance_ly: Optional[float] = None
    spectral_type: Optional[str] = None
    spectral_class: Optional[str] = None
    constellation_iau: Optional[str] = None


class CataloguedStarDetail(CataloguedStarSummary):
    coord_epoch: float
    parallax_mas: Optional[float] = None
    parallax_error_mas: Optional[float] = None
    pmra_mas_yr: Optional[float] = None
    pmdec_mas_yr: Optional[float] = None
    mag_band: Optional[str] = None
    absolute_mag: Optional[float] = None
    color_index: Optional[float] = None
    teff_k: Optional[float] = None
    dataset_version: str
    cross_matches: List[dict] = []
