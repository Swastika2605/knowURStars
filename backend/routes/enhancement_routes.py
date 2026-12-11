"""Image enhancement routes."""

import json
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database import get_app_db
from backend.database_models.observation_model import UserObservation
from backend.database_models.user_model import User
from backend.schemas.image_schema import EnhancementRequest, EnhancementResponse
from backend.services.authentication import (
    assert_observation_access,
    get_current_user_optional,
    get_guest_session_token,
    hash_guest_session_token,
    sign_upload_url,
)
from backend.services.image_enhancement import enhance_night_sky_image

router = APIRouter(prefix="/api/enhance", tags=["Image Enhancement"])


@router.post("", response_model=EnhancementResponse)
def enhance_observation(
    payload: EnhancementRequest,
    request: Request,
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_app_db),
):
    obs = db.get(UserObservation, payload.observation_id)
    if obs is None:
        raise HTTPException(status_code=404, detail="Observation not found.")
    assert_observation_access(
        obs,
        current_user,
        hash_guest_session_token(get_guest_session_token(request)),
    )

    orig_filename = Path(obs.image_path).name
    orig_path = settings.UPLOADS_DIR / orig_filename
    if not orig_path.exists():
        raise HTTPException(status_code=404, detail="Original image file is missing on disk.")

    res = enhance_night_sky_image(
        observation_id=obs.id,
        original_path=orig_path,
        original_url=obs.image_path,
        denoise=payload.denoise,
        clahe_contrast=payload.clahe_contrast,
        deconvolve_sharpen=payload.deconvolve_sharpen,
        background_flatten=payload.background_flatten,
        use_neural_restoration=payload.use_neural_restoration,
    )

    obs.enhanced_image_path = res.enhanced_image_url
    obs.enhancement_applied = True
    obs.enhancement_metadata_json = json.dumps(
        {
            "operations_applied": res.operations_applied,
            "centroid_drift_px": res.centroid_drift_px,
            "artifact_warning_count": res.artifact_warning_count,
            "quality_after_score": res.quality_after.quality_score,
        }
    )
    obs.processing_status = "enhanced"
    db.commit()
    res.original_image_url = sign_upload_url(res.original_image_url, obs.user_id) or res.original_image_url
    res.enhanced_image_url = sign_upload_url(res.enhanced_image_url, obs.user_id) or res.enhanced_image_url
    return res
