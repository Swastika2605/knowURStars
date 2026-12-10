"""Observation history endpoints for authenticated users (and recent local observations)."""

import json
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database import get_app_db
from backend.database_models.observation_model import UserObservation
from backend.database_models.user_model import User
from backend.services.authentication import get_current_user_optional, require_current_user, sign_upload_url

router = APIRouter(prefix="/api/history", tags=["Observation History"])


@router.get("")
def list_observations(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_app_db),
):
    q = db.query(UserObservation)
    if current_user is not None:
        q = q.filter(UserObservation.user_id == current_user.id)
    else:
        q = q.filter(UserObservation.user_id.is_(None))

    total = q.count()
    rows = (
        q.order_by(UserObservation.upload_timestamp.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return {
        "authenticated": current_user is not None,
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [
            {
                "observation_id": o.id,
                "image_filename": o.image_filename,
                "image_url": sign_upload_url(o.image_path, o.user_id),
                "enhanced_image_url": sign_upload_url(o.enhanced_image_path, o.user_id),
                "upload_timestamp": o.upload_timestamp.isoformat(),
                "quality_score": o.quality_score,
                "quality_verdict": o.quality_verdict,
                "enhancement_applied": o.enhancement_applied,
                "detected_stars_count": o.detected_stars_count,
                "identified_constellation_iau": o.identified_constellation_iau,
                "identified_constellation_name": o.identified_constellation_name,
                "star_detection_confidence": o.star_detection_confidence,
                "constellation_match_confidence": o.constellation_match_confidence,
                "processing_status": o.processing_status,
            }
            for o in rows
        ],
    }


@router.delete("/{observation_id}")
def delete_observation(
    observation_id: int,
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_app_db),
):
    obs = db.get(UserObservation, observation_id)
    if obs is None:
        raise HTTPException(status_code=404, detail="Observation not found.")

    if obs.user_id is not None:
        if current_user is None or obs.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="Not authorized to delete this observation.")

    # Clean up stored files
    orig_file = settings.UPLOADS_DIR / Path(obs.image_path).name
    orig_file.unlink(missing_ok=True)
    if obs.enhanced_image_path:
        enh_file = settings.UPLOADS_DIR / "enhanced" / Path(obs.enhanced_image_path).name
        enh_file.unlink(missing_ok=True)

    db.delete(obs)
    db.commit()
    return {"deleted": True, "observation_id": observation_id}
