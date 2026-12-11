"""Image upload, observation retrieval, and ownership-protected file delivery endpoints."""

import hmac
import json
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database import get_app_db
from backend.database_models.observation_model import UserObservation
from backend.database_models.user_model import User
from backend.schemas.image_schema import ImageUploadResponse
from backend.services.authentication import (
    assert_observation_access,
    get_current_user_optional,
    get_guest_session_token,
    hash_guest_session_token,
    sign_upload_url,
    verify_upload_signature,
)
from backend.services.quality_assessment import assess_image_quality
from backend.utils.file_utils import save_validated_upload
from backend.utils.image_utils import load_image_bgr

router = APIRouter(tags=["Images"])


@router.post("/api/images/upload", response_model=ImageUploadResponse)
async def upload_night_sky_image(
    request: Request,
    file: UploadFile = File(...),
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_app_db),
):
    saved_path, safe_name, raw_bytes = await save_validated_upload(file)
    try:
        img_bgr = load_image_bgr(saved_path)
    except Exception as exc:
        saved_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"Corrupt or unreadable image: {exc}") from exc

    h, w = img_bgr.shape[:2]
    quality_report = assess_image_quality(img_bgr)
    clean_client_name = Path(file.filename or safe_name).name[:180] or safe_name

    obs = UserObservation(
        user_id=current_user.id if current_user else None,
        guest_session_hash=(
            hash_guest_session_token(get_guest_session_token(request))
            if current_user is None
            else None
        ),
        image_filename=clean_client_name,
        image_path=f"/uploads/{safe_name}",
        quality_score=quality_report.quality_score,
        quality_verdict=quality_report.verdict,
        quality_report_json=quality_report.model_dump_json(),
        processing_status="quality_assessed",
    )
    db.add(obs)
    db.commit()
    db.refresh(obs)

    return ImageUploadResponse(
        observation_id=obs.id,
        filename=obs.image_filename,
        image_url=sign_upload_url(obs.image_path, obs.user_id) or obs.image_path,
        width=w,
        height=h,
        file_size_bytes=len(raw_bytes),
        quality_report=quality_report,
    )


@router.get("/api/images/{observation_id}")
def get_observation_summary(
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

    return {
        "observation_id": obs.id,
        "user_id": obs.user_id,
        "image_filename": obs.image_filename,
        "image_url": sign_upload_url(obs.image_path, obs.user_id),
        "enhanced_image_url": sign_upload_url(obs.enhanced_image_path, obs.user_id),
        "upload_timestamp": obs.upload_timestamp.isoformat(),
        "quality_score": obs.quality_score,
        "quality_verdict": obs.quality_verdict,
        "quality_report": json.loads(obs.quality_report_json) if obs.quality_report_json else None,
        "enhancement_applied": obs.enhancement_applied,
        "enhancement_metadata": json.loads(obs.enhancement_metadata_json) if obs.enhancement_metadata_json else None,
        "detected_stars_count": obs.detected_stars_count,
        "detected_stars": json.loads(obs.detected_stars_json) if obs.detected_stars_json else [],
        "identified_constellation_iau": obs.identified_constellation_iau,
        "identified_constellation_name": obs.identified_constellation_name,
        "star_detection_confidence": obs.star_detection_confidence,
        "constellation_match_confidence": obs.constellation_match_confidence,
        "plate_solution": json.loads(obs.plate_solution_json) if obs.plate_solution_json else None,
        "processing_status": obs.processing_status,
    }


def _authorize_file_request(
    stored_rel_path: str,
    obs: Optional[UserObservation],
    current_user: Optional[User],
    exp: Optional[int],
    sig: Optional[str],
    guest_hash: Optional[str],
) -> None:
    if obs is None:
        # An orphan has no ownership record, so it cannot be authorized safely.
        raise HTTPException(status_code=404, detail="Image not found.")
    if obs.user_id is None:
        if (
            obs.guest_session_hash
            and guest_hash
            and hmac.compare_digest(obs.guest_session_hash, guest_hash)
        ):
            return
        raise HTTPException(status_code=403, detail="Not authorized to view this guest image.")
    if current_user is not None and current_user.id == obs.user_id:
        return
    if verify_upload_signature(stored_rel_path, obs.user_id, exp, sig):
        return
    raise HTTPException(status_code=403, detail="Not authorized to view this observation image.")


@router.get("/uploads/{filename}")
def serve_protected_upload(
    filename: str,
    request: Request,
    exp: Optional[int] = Query(default=None),
    sig: Optional[str] = Query(default=None),
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_app_db),
):
    safe_name = Path(filename).name
    rel_path = f"/uploads/{safe_name}"
    file_path = (settings.UPLOADS_DIR / safe_name).resolve()
    if not file_path.is_file() or file_path.parent != settings.UPLOADS_DIR.resolve():
        raise HTTPException(status_code=404, detail="Image not found.")

    obs = db.query(UserObservation).filter(UserObservation.image_path == rel_path).first()
    _authorize_file_request(
        rel_path,
        obs,
        current_user,
        exp,
        sig,
        hash_guest_session_token(get_guest_session_token(request)),
    )
    return FileResponse(str(file_path))


@router.get("/uploads/enhanced/{filename}")
def serve_protected_enhanced_upload(
    filename: str,
    request: Request,
    exp: Optional[int] = Query(default=None),
    sig: Optional[str] = Query(default=None),
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_app_db),
):
    safe_name = Path(filename).name
    rel_path = f"/uploads/enhanced/{safe_name}"
    enh_dir = (settings.UPLOADS_DIR / "enhanced").resolve()
    file_path = (enh_dir / safe_name).resolve()
    if not file_path.is_file() or file_path.parent != enh_dir:
        raise HTTPException(status_code=404, detail="Enhanced image not found.")

    obs = db.query(UserObservation).filter(UserObservation.enhanced_image_path == rel_path).first()
    _authorize_file_request(
        rel_path,
        obs,
        current_user,
        exp,
        sig,
        hash_guest_session_token(get_guest_session_token(request)),
    )
    return FileResponse(str(file_path))
