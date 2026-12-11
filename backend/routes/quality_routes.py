"""Image quality assessment routes."""

import json
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database import get_app_db
from backend.database_models.observation_model import UserObservation
from backend.database_models.user_model import User
from backend.schemas.image_schema import ImageQualityReport
from backend.services.authentication import (
    assert_observation_access,
    get_current_user_optional,
    get_guest_session_token,
    hash_guest_session_token,
)
from backend.services.quality_assessment import assess_image_quality
from backend.utils.image_utils import load_image_bgr

router = APIRouter(prefix="/api/quality", tags=["Quality Assessment"])


@router.get("/{observation_id}", response_model=ImageQualityReport)
def get_observation_quality(
    observation_id: int,
    request: Request,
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

    if obs.quality_report_json:
        return ImageQualityReport(**json.loads(obs.quality_report_json))

    filename = Path(obs.image_path).name
    img_bgr = load_image_bgr(settings.UPLOADS_DIR / filename)
    report = assess_image_quality(img_bgr)
    obs.quality_score = report.quality_score
    obs.quality_verdict = report.verdict
    obs.quality_report_json = report.model_dump_json()
    db.commit()
    return report
