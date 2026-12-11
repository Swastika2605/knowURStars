"""Token validation and privacy-filtered serializers for public observation reports."""

import json
import re
from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.database_models.observation_model import UserObservation
from backend.database_models.share_model import ObservationShareLink
from backend.services.authentication import hash_token


def parse_json_object(raw: Optional[str]) -> dict:
    try:
        value = json.loads(raw) if raw else {}
    except (TypeError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def resolve_active_share(token: str, db: Session) -> tuple[ObservationShareLink, UserObservation]:
    if len(token) != 43 or not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        raise HTTPException(status_code=404, detail="Shared report not found or expired.")
    link = db.query(ObservationShareLink).filter(
        ObservationShareLink.token_hash == hash_token(token)
    ).first()
    if link is None or link.revoked_at is not None:
        raise HTTPException(status_code=404, detail="Shared report not found or expired.")
    expires_at = link.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=404, detail="Shared report not found or expired.")
    obs = db.get(UserObservation, link.observation_id)
    if obs is None:
        raise HTTPException(status_code=404, detail="Shared report not found or expired.")
    return link, obs


def safe_quality_report(obs: UserObservation) -> dict:
    report = parse_json_object(obs.quality_report_json)
    metrics = report.get("metrics") if isinstance(report.get("metrics"), list) else []
    safe_metrics = []
    for metric in metrics[:20]:
        if not isinstance(metric, dict):
            continue
        safe_metrics.append({
            "name": str(metric.get("name", ""))[:80],
            "value": metric.get("value"),
            "unit": str(metric.get("unit", ""))[:32],
            "status": str(metric.get("status", ""))[:24],
            "recommendation": str(metric.get("recommendation") or "")[:240],
        })
    issues = report.get("issues")
    recommendations = report.get("recommendations")
    return {
        "score": obs.quality_score,
        "verdict": obs.quality_verdict,
        "issues": [str(value)[:240] for value in issues[:12]] if isinstance(issues, list) else [],
        "recommendations": [str(value)[:240] for value in recommendations[:12]]
        if isinstance(recommendations, list) else [],
        "metrics": safe_metrics,
    }


def safe_match_summary(obs: UserObservation) -> dict:
    summary = parse_json_object(obs.match_summary_json)
    primary = summary.get("primary_match")
    if not isinstance(primary, dict):
        primary = None
    safe_primary = None
    if primary:
        safe_stars = []
        raw_stars = primary.get("matched_stars")
        for star in raw_stars[:20] if isinstance(raw_stars, list) else []:
            if not isinstance(star, dict):
                continue
            safe_stars.append({
                "name": str(star.get("name", ""))[:80],
                "ra_deg": star.get("ra_deg"),
                "dec_deg": star.get("dec_deg"),
                "apparent_mag": star.get("apparent_mag"),
                "residual_px": star.get("residual_px"),
            })
        safe_primary = {
            "name": str(primary.get("name", ""))[:80],
            "iau_code": str(primary.get("iau_code", ""))[:8],
            "matched_star_count": primary.get("matched_star_count"),
            "total_pattern_stars": primary.get("total_pattern_stars"),
            "mean_residual_px": primary.get("mean_residual_px"),
            "estimated_fov_deg": primary.get("estimated_fov_deg"),
            "rotation_deg": primary.get("rotation_deg"),
            "matched_stars": safe_stars,
        }
    raw_plate = parse_json_object(obs.plate_solution_json)
    plate_keys = (
        "projection", "epoch", "image_center_ra_deg", "image_center_dec_deg",
        "fov_width_deg", "pixel_scale_arcsec_per_px", "rotation_deg", "rms_residual_px",
    )
    safe_plate = {key: raw_plate[key] for key in plate_keys if key in raw_plate}
    return {
        "identified": bool(summary.get("identified", False)),
        "uncertainty_note": str(summary.get("uncertainty_note", ""))[:400],
        "primary_match": safe_primary,
        "plate_solution": safe_plate,
    }
