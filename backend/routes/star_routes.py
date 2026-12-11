"""Star detection routes."""

import json
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database import get_app_db
from backend.database_models.observation_model import UserObservation
from backend.database_models.user_model import User
from backend.schemas.star_schema import StarDetectionResponse
from backend.services.authentication import (
    assert_observation_access,
    get_current_user_optional,
    get_guest_session_token,
    hash_guest_session_token,
)
from backend.services.confidence_calculation import compute_star_detection_confidence
from backend.services.quality_assessment import is_night_sky_image
from backend.services.star_detection import detect_star_candidates
from backend.services.star_filtering import filter_star_candidates
from backend.utils.image_utils import load_image_bgr

router = APIRouter(prefix="/api/stars", tags=["Star Detection"])


@router.post("/detect/{observation_id}", response_model=StarDetectionResponse)
def detect_stars_for_observation(
    observation_id: int,
    request: Request,
    use_enhanced: bool = Query(default=False),
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_app_db),
):
    obs = db.get(UserObservation, observation_id)
    if obs is None:
        raise HTTPException(status_code=404, detail="Observation not found.")
    assert_observation_access(
        obs,
        current_user,
        hash_guest_session_token(get_guest_session_token(request)),
    )

    orig_path = settings.UPLOADS_DIR / Path(obs.image_path).name
    if not orig_path.exists():
        raise HTTPException(status_code=404, detail="Original observation image not found.")
    orig_bgr = load_image_bgr(orig_path)

    source_label = "original"
    target_bgr = orig_bgr
    compare_orig = None

    if use_enhanced and obs.enhanced_image_path:
        enh_path = settings.UPLOADS_DIR / "enhanced" / Path(obs.enhanced_image_path).name
        if enh_path.exists():
            target_bgr = load_image_bgr(enh_path)
            compare_orig = orig_bgr
            source_label = "enhanced"

    is_sky, _, _ = is_night_sky_image(orig_bgr)
    if not is_sky:
        obs.detected_stars_count = 0
        obs.detected_stars_json = "[]"
        obs.star_detection_confidence = 0.0
        obs.processing_status = "rejected_non_sky"
        db.commit()
        return StarDetectionResponse(
            observation_id=obs.id,
            image_source=source_label,
            total_candidates=0,
            filtered_detections=0,
            confirmed_matches=0,
            star_detection_confidence=0.0,
            stars=[],
        )

    candidates, _ = detect_star_candidates(target_bgr, original_bgr=compare_orig)
    filtered, rejected = filter_star_candidates(candidates)
    conf = compute_star_detection_confidence(filtered, rejected)

    obs.detected_stars_count = len(filtered)
    obs.detected_stars_json = json.dumps([s.model_dump() for s in filtered])
    obs.star_detection_confidence = conf
    obs.processing_status = "stars_detected"
    db.commit()

    return StarDetectionResponse(
        observation_id=obs.id,
        image_source=source_label,
        total_candidates=len(candidates),
        filtered_detections=len(filtered),
        confirmed_matches=sum(1 for s in filtered if s.confirmed_catalogue_star_id is not None),
        star_detection_confidence=conf,
        stars=filtered,
    )
