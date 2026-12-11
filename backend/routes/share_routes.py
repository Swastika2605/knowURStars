"""Read-only public endpoints for explicitly shared observation reports."""

from pathlib import Path

import cv2
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database import get_app_db
from backend.services.shared_reports import (
    resolve_active_share,
    safe_match_summary,
    safe_quality_report,
)
from backend.utils.image_utils import load_image_bgr, resize_for_processing

router = APIRouter(prefix="/api/share", tags=["Shared Observation Reports"])


@router.get("/{token}")
def get_public_report(token: str, db: Session = Depends(get_app_db)):
    _, obs = resolve_active_share(token, db)
    image_path = (settings.UPLOADS_DIR / Path(obs.image_path).name).resolve()
    if image_path.parent != settings.UPLOADS_DIR.resolve() or not image_path.is_file():
        raise HTTPException(status_code=404, detail="Shared report image is unavailable.")

    return {
        "observed_on": obs.upload_timestamp.date().isoformat(),
        "constellation": {
            "name": obs.identified_constellation_name,
            "iau_code": obs.identified_constellation_iau,
        },
        "detected_stars_count": obs.detected_stars_count,
        "quality": safe_quality_report(obs),
        "confidence": {
            "star_detection": obs.star_detection_confidence,
            "constellation_match": obs.constellation_match_confidence,
        },
        "match": safe_match_summary(obs),
        "image_endpoint": f"/api/share/{token}/image",
    }


@router.get("/{token}/image")
def get_public_report_image(token: str, db: Session = Depends(get_app_db)):
    _, obs = resolve_active_share(token, db)
    image_path = (settings.UPLOADS_DIR / Path(obs.image_path).name).resolve()
    if image_path.parent != settings.UPLOADS_DIR.resolve() or not image_path.is_file():
        raise HTTPException(status_code=404, detail="Shared report image is unavailable.")
    try:
        image = load_image_bgr(image_path)
        image, _ = resize_for_processing(image, max_dim=2000)
        ok, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 90])
    except Exception as exc:
        raise HTTPException(status_code=404, detail="Shared report image is unavailable.") from exc
    if not ok:
        raise HTTPException(status_code=404, detail="Shared report image is unavailable.")
    return Response(
        content=encoded.tobytes(),
        media_type="image/jpeg",
        headers={
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "Content-Disposition": "inline",
        },
    )
