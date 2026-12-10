"""Image upload, quality assessment, and enhancement schemas."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class QualityMetricDetail(BaseModel):
    name: str
    value: float
    unit: str
    status: str  # good, warning, poor
    threshold_basis: str
    recommendation: Optional[str] = None


class ImageQualityReport(BaseModel):
    quality_score: float = Field(..., ge=0.0, le=100.0)
    verdict: str  # suitable, marginal, unsuitable
    resolution_width: int
    resolution_height: int
    metrics: List[QualityMetricDetail]
    issues: List[str]
    recommendations: List[str]
    calibration_reference: str


class ImageUploadResponse(BaseModel):
    observation_id: int
    filename: str
    image_url: str
    width: int
    height: int
    file_size_bytes: int
    quality_report: ImageQualityReport


class EnhancementRequest(BaseModel):
    observation_id: int
    denoise: bool = True
    clahe_contrast: bool = True
    deconvolve_sharpen: bool = True
    background_flatten: bool = True
    use_neural_restoration: bool = False


class EnhancementResponse(BaseModel):
    observation_id: int
    original_image_url: str
    enhanced_image_url: str
    operations_applied: List[str]
    quality_before: ImageQualityReport
    quality_after: ImageQualityReport
    centroid_drift_px: float
    scientific_disclaimer: str
    artifact_warning_count: int
