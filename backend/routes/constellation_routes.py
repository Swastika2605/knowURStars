"""Constellation identification and reference routes."""

import json
import time
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database import get_app_db, warehouse_session
from backend.database_models.catalogue_model import DimObservationDate
from backend.database_models.observation_model import UserObservation
from backend.database_models.pipeline_model import FactIdentificationResult
from backend.database_models.user_model import User
from backend.schemas.constellation_schema import ConstellationDetail, IdentificationResponse
from backend.services.astronomical_data import get_reference_catalogue_cache
from backend.services.authentication import (
    assert_observation_access,
    get_current_user_optional,
    get_guest_session_token,
    hash_guest_session_token,
)
from backend.services.constellation_identification import (
    identify_constellation,
    load_constellations_reference,
)
from backend.services.star_detection import detect_star_candidates
from backend.services.star_filtering import filter_star_candidates
from backend.services.quality_assessment import is_night_sky_image
from backend.utils.image_utils import load_image_bgr

router = APIRouter(prefix="/api/constellations", tags=["Constellations"])


@router.get("")
def list_constellations():
    return {"constellations": load_constellations_reference()}


@router.get("/{iau_code}", response_model=ConstellationDetail)
def get_constellation_detail(iau_code: str):
    for c in load_constellations_reference():
        if c["iau_code"].lower() == iau_code.lower():
            return ConstellationDetail(**c)
    raise HTTPException(status_code=404, detail=f"Constellation '{iau_code}' not found.")


@router.post("/identify/{observation_id}", response_model=IdentificationResponse)
def identify_observation_constellation(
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

    t0 = time.perf_counter()
    orig_path = settings.UPLOADS_DIR / Path(obs.image_path).name
    if not orig_path.exists():
        raise HTTPException(status_code=404, detail="Original observation image not found.")
    orig_bgr = load_image_bgr(orig_path)

    target_bgr = orig_bgr
    compare_orig = None
    if use_enhanced and obs.enhanced_image_path:
        enh_path = settings.UPLOADS_DIR / "enhanced" / Path(obs.enhanced_image_path).name
        if enh_path.exists():
            target_bgr = load_image_bgr(enh_path)
            compare_orig = orig_bgr

    h, w = target_bgr.shape[:2]
    is_sky, bg_median, dark_frac = is_night_sky_image(orig_bgr)
    if not is_sky:
        result = IdentificationResponse(
            observation_id=obs.id,
            image_quality_score=float(obs.quality_score or 0.0),
            star_detection_confidence=0.0,
            constellation_match_confidence=0.0,
            identified=False,
            uncertainty_note=(
                f"Not a night-sky photograph: background luminance is {round(bg_median * 100, 1)}% "
                f"with only {round(dark_frac * 100, 1)}% dark sky pixels. "
                "Please upload a real night-sky photograph taken in darkness."
            ),
        )
        obs.detected_stars_count = 0
        obs.detected_stars_json = "[]"
        obs.star_detection_confidence = 0.0
        obs.constellation_match_confidence = 0.0
        obs.plate_solution_json = None
        obs.match_summary_json = None
        obs.identified_constellation_iau = None
        obs.identified_constellation_name = None
        obs.processing_status = "rejected_non_sky"
        db.commit()
        return result

    candidates, _ = detect_star_candidates(target_bgr, original_bgr=compare_orig)
    filtered, rejected = filter_star_candidates(candidates)

    cat_cache = get_reference_catalogue_cache()
    result = identify_constellation(
        observation_id=obs.id,
        detected_stars=filtered,
        rejected_star_count=rejected,
        image_quality_score=float(obs.quality_score or 0.0),
        image_width=w,
        image_height=h,
        catalogue_stars=cat_cache,
    )
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    obs.detected_stars_count = len(filtered)
    obs.detected_stars_json = json.dumps([s.model_dump() for s in filtered])
    obs.star_detection_confidence = result.star_detection_confidence
    obs.constellation_match_confidence = result.constellation_match_confidence
    obs.plate_solution_json = json.dumps(result.plate_solution) if result.plate_solution else None
    primary_match = result.primary_match
    obs.match_summary_json = json.dumps({
        "identified": result.identified,
        "uncertainty_note": result.uncertainty_note,
        "primary_match": ({
            "name": primary_match.name,
            "iau_code": primary_match.iau_code,
            "matched_star_count": primary_match.matched_star_count,
            "total_pattern_stars": primary_match.total_pattern_stars,
            "mean_residual_px": primary_match.mean_residual_px,
            "estimated_fov_deg": primary_match.estimated_fov_deg,
            "rotation_deg": primary_match.rotation_deg,
            "matched_stars": [
                {
                    "name": star.star_name,
                    "ra_deg": star.ra_deg,
                    "dec_deg": star.dec_deg,
                    "apparent_mag": star.apparent_mag,
                    "residual_px": star.residual_px,
                }
                for star in primary_match.matched_stars
            ],
        } if primary_match else None),
    })
    if result.identified and result.primary_match:
        obs.identified_constellation_iau = result.primary_match.iau_code
        obs.identified_constellation_name = result.primary_match.name
    obs.processing_status = "identified" if result.identified else "unidentified"
    db.commit()

    # Log analytical fact record in warehouse DB
    try:
        q_report = json.loads(obs.quality_report_json) if obs.quality_report_json else {}
        issues = q_report.get("issues", [])
        with warehouse_session() as wdb:
            d_row = wdb.query(DimObservationDate).order_by(DimObservationDate.date_key.desc()).first()
            wdb.add(
                FactIdentificationResult(
                    observation_id=obs.id,
                    date_key=d_row.date_key if d_row else None,
                    source_mode="upload",
                    identified_constellation_iau=(
                        result.primary_match.iau_code if result.identified and result.primary_match else None
                    ),
                    success=result.identified,
                    detected_stars_count=len(filtered),
                    matched_stars_count=(
                        result.primary_match.matched_star_count if result.primary_match else 0
                    ),
                    image_quality_score=obs.quality_score,
                    image_quality_verdict=obs.quality_verdict,
                    primary_quality_issue=issues[0] if issues else None,
                    star_detection_confidence=result.star_detection_confidence,
                    constellation_match_confidence=result.constellation_match_confidence,
                    processing_ms=elapsed_ms,
                )
            )
    except Exception:
        pass

    return result
