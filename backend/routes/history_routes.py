"""Observation history endpoints for authenticated users (and recent local observations)."""

import json
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database import get_app_db
from backend.database_models.observation_model import UserObservation
from backend.database_models.share_model import ObservationShareLink
from backend.database_models.user_model import User
from backend.schemas.journal_schema import ObservationJournalUpdate, ObservationShareCreate
from backend.services.authentication import (
    assert_observation_access,
    get_current_user_optional,
    get_guest_session_token,
    hash_guest_session_token,
    hash_token,
    require_current_user,
    sign_upload_url,
)

router = APIRouter(prefix="/api/history", tags=["Observation History"])


def _journal_payload(obs: UserObservation) -> dict:
    try:
        values = json.loads(obs.journal_json) if obs.journal_json else {}
    except (TypeError, json.JSONDecodeError):
        values = {}
    if not isinstance(values, dict):
        values = {}
    return {
        "observation_id": obs.id,
        "notes": obs.notes or "",
        "location_label": values.get("location_label", ""),
        "latitude_deg": values.get("latitude_deg"),
        "longitude_deg": values.get("longitude_deg"),
        "equipment": values.get("equipment", ""),
        "focal_length_mm": values.get("focal_length_mm"),
        "exposure_seconds": values.get("exposure_seconds"),
        "iso": values.get("iso"),
    }


def _get_owned_observation(
    observation_id: int,
    request: Request,
    current_user: Optional[User],
    db: Session,
) -> UserObservation:
    obs = db.get(UserObservation, observation_id)
    if obs is None:
        raise HTTPException(status_code=404, detail="Observation not found.")
    assert_observation_access(
        obs,
        current_user,
        hash_guest_session_token(get_guest_session_token(request)),
    )
    return obs




@router.get("")
def list_observations(
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_app_db),
):
    q = db.query(UserObservation)
    if current_user is not None:
        q = q.filter(UserObservation.user_id == current_user.id)
    else:
        guest_hash = hash_guest_session_token(get_guest_session_token(request))
        q = q.filter(
            UserObservation.user_id.is_(None),
            UserObservation.guest_session_hash == guest_hash if guest_hash else False,
        )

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
                "notes": o.notes or "",
            }
            for o in rows
        ],
    }


@router.get("/{observation_id}/journal")
def get_observation_journal(
    observation_id: int,
    request: Request,
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_app_db),
):
    obs = _get_owned_observation(observation_id, request, current_user, db)
    return _journal_payload(obs)


@router.put("/{observation_id}/journal")
def update_observation_journal(
    observation_id: int,
    payload: ObservationJournalUpdate,
    request: Request,
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_app_db),
):
    if (payload.latitude_deg is None) != (payload.longitude_deg is None):
        raise HTTPException(status_code=422, detail="Enter both latitude and longitude, or leave both blank.")
    obs = _get_owned_observation(observation_id, request, current_user, db)
    obs.notes = payload.notes or None
    obs.journal_json = json.dumps({
        "location_label": payload.location_label,
        "latitude_deg": payload.latitude_deg,
        "longitude_deg": payload.longitude_deg,
        "equipment": payload.equipment,
        "focal_length_mm": payload.focal_length_mm,
        "exposure_seconds": payload.exposure_seconds,
        "iso": payload.iso,
    })
    db.commit()
    db.refresh(obs)
    return _journal_payload(obs)


@router.get("/{observation_id}/share")
def get_share_status(
    observation_id: int,
    request: Request,
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_app_db),
):
    obs = _get_owned_observation(observation_id, request, current_user, db)
    now = datetime.now(timezone.utc)
    links = db.query(ObservationShareLink).filter(
        ObservationShareLink.observation_id == obs.id,
        ObservationShareLink.revoked_at.is_(None),
        ObservationShareLink.expires_at > now,
    ).order_by(ObservationShareLink.created_at.desc()).all()
    if not links:
        return {"active": False, "expires_at": None}
    expires_at = links[0].expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    return {"active": True, "expires_at": expires_at.isoformat()}


@router.post("/{observation_id}/share", status_code=201)
def create_share_link(
    observation_id: int,
    payload: ObservationShareCreate,
    request: Request,
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_app_db),
):
    obs = _get_owned_observation(observation_id, request, current_user, db)
    image_path = (settings.UPLOADS_DIR / Path(obs.image_path).name).resolve()
    if image_path.parent != settings.UPLOADS_DIR.resolve() or not image_path.is_file():
        raise HTTPException(status_code=409, detail="The observation image is no longer available to share.")

    now = datetime.now(timezone.utc)
    db.query(ObservationShareLink).filter(
        ObservationShareLink.observation_id == obs.id,
        ObservationShareLink.revoked_at.is_(None),
    ).update({"revoked_at": now}, synchronize_session=False)
    token = secrets.token_urlsafe(32)
    expires_at = now + timedelta(days=payload.expires_in_days)
    db.add(ObservationShareLink(
        observation_id=obs.id,
        token_hash=hash_token(token),
        created_at=now,
        expires_at=expires_at,
    ))
    db.commit()
    return {
        "share_path": f"/pages/share.html?token={token}",
        "expires_at": expires_at.isoformat(),
        "expires_in_days": payload.expires_in_days,
    }


@router.delete("/{observation_id}/share")
def revoke_share_link(
    observation_id: int,
    request: Request,
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_app_db),
):
    obs = _get_owned_observation(observation_id, request, current_user, db)
    now = datetime.now(timezone.utc)
    count = db.query(ObservationShareLink).filter(
        ObservationShareLink.observation_id == obs.id,
        ObservationShareLink.revoked_at.is_(None),
    ).update({"revoked_at": now}, synchronize_session=False)
    db.commit()
    return {"revoked": bool(count)}


@router.delete("/{observation_id}")
def delete_observation(
    observation_id: int,
    current_user: User = Depends(require_current_user),
    db: Session = Depends(get_app_db),
):
    obs = db.get(UserObservation, observation_id)
    if obs is None:
        raise HTTPException(status_code=404, detail="Observation not found.")

    if obs.user_id is None or obs.user_id != current_user.id:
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
