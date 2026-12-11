"""Constellation identification engine integrating geometric matching, plate solving, and overlays."""

import json
import math
from pathlib import Path
from typing import Any, Dict, List

from backend.schemas.constellation_schema import (
    ConstellationCandidateMatch,
    ConstellationLineOverlay,
    IdentificationResponse,
    MatchedStarPair,
)
from backend.schemas.star_schema import DetectedStar
from backend.services.confidence_calculation import (
    compute_constellation_match_confidence,
    compute_star_detection_confidence,
)
from backend.services.pattern_matching import match_constellation_pattern
from backend.services.plate_solver import (
    annotate_detected_stars_with_plate,
    build_plate_solution,
    project_sky_point_to_pixel,
)

_CONSTELLATIONS_CACHE: List[Dict[str, Any]] | None = None


def load_constellations_reference() -> List[Dict[str, Any]]:
    global _CONSTELLATIONS_CACHE
    if _CONSTELLATIONS_CACHE is None:
        path = Path(__file__).resolve().parent.parent / "data" / "constellations.json"
        _CONSTELLATIONS_CACHE = json.loads(path.read_text(encoding="utf-8")).get(
            "constellations", []
        )
    return _CONSTELLATIONS_CACHE


def _build_overlay_lines(
    constellation: Dict[str, Any],
    plate_solution: Dict[str, Any],
    matched_stars: List[MatchedStarPair],
) -> List[ConstellationLineOverlay]:
    hip_to_star = {s["hip"]: s for s in constellation.get("key_stars", [])}
    hip_to_matched_px = {m.hip_id: (m.pixel_x, m.pixel_y) for m in matched_stars}

    overlays: List[ConstellationLineOverlay] = []
    for h1, h2 in constellation.get("lines", []):
        s1 = hip_to_star.get(h1)
        s2 = hip_to_star.get(h2)
        if not s1 or not s2:
            continue
        p1 = hip_to_matched_px.get(h1) or project_sky_point_to_pixel(
            float(s1["ra_deg"]), float(s1["dec_deg"]), plate_solution
        )
        p2 = hip_to_matched_px.get(h2) or project_sky_point_to_pixel(
            float(s2["ra_deg"]), float(s2["dec_deg"]), plate_solution
        )
        if p1 is None or p2 is None:
            continue
        overlays.append(
            ConstellationLineOverlay(
                from_x=p1[0],
                from_y=p1[1],
                to_x=p2[0],
                to_y=p2[1],
                from_name=s1["name"],
                to_name=s2["name"],
                from_hip=int(h1),
                to_hip=int(h2),
                both_matched=(h1 in hip_to_matched_px and h2 in hip_to_matched_px),
            )
        )
    return overlays


def identify_constellation(
    observation_id: int,
    detected_stars: List[DetectedStar],
    rejected_star_count: int,
    image_quality_score: float,
    image_width: int,
    image_height: int,
    catalogue_stars: List[Dict[str, Any]],
) -> IdentificationResponse:
    """Identify matching constellations using triangle invariants against reference sky data."""
    star_conf = compute_star_detection_confidence(detected_stars, rejected_star_count)
    diag = math.hypot(image_width, image_height)

    if len(detected_stars) < 3:
        return IdentificationResponse(
            observation_id=observation_id,
            image_quality_score=image_quality_score,
            star_detection_confidence=star_conf,
            constellation_match_confidence=0.0,
            identified=False,
            uncertainty_note="Fewer than 3 reliable star detections available; cannot form geometric asterism triangles.",
        )

    constellations = load_constellations_reference()
    hypotheses: List[Dict[str, Any]] = []
    for const in constellations:
        hyp = match_constellation_pattern(
            detected_stars, const, image_width=image_width, image_height=image_height
        )
        if hyp is not None:
            hypotheses.append(hyp)

    if not hypotheses:
        return IdentificationResponse(
            observation_id=observation_id,
            image_quality_score=image_quality_score,
            star_detection_confidence=star_conf,
            constellation_match_confidence=0.0,
            identified=False,
            uncertainty_note=(
                "No reference constellation pattern matched within geometric tolerances. "
                "Try capturing a wider field of view or ensuring at least 4 bright constellation stars are visible."
            ),
        )

    hypotheses.sort(key=lambda h: h["hyp_score"], reverse=True)
    second_score = hypotheses[1]["hyp_score"] if len(hypotheses) > 1 else 0.0

    candidates: List[ConstellationCandidateMatch] = []
    best_plate: Dict[str, Any] | None = None

    for idx, hyp in enumerate(hypotheses[:3]):
        const = hyp["constellation"]
        plate = build_plate_solution(hyp, image_width=image_width, image_height=image_height)
        if idx == 0:
            best_plate = plate

        matched_pairs = [
            MatchedStarPair(
                detection_id=m["detection_id"],
                pixel_x=m["pixel_x"],
                pixel_y=m["pixel_y"],
                hip_id=m["hip_id"],
                star_name=m["star_name"],
                ra_deg=m["ra_deg"],
                dec_deg=m["dec_deg"],
                apparent_mag=m["apparent_mag"],
                residual_px=m["residual_px"],
            )
            for m in hyp["matched_stars"]
        ]
        overlay_lines = _build_overlay_lines(const, plate, matched_pairs)
        match_conf = compute_constellation_match_confidence(
            matched_count=hyp["matched_count"],
            total_pattern_stars=hyp["total_pattern_stars"],
            mean_residual_px=hyp["mean_residual_px"],
            image_diag_px=diag,
            second_best_score=second_score if idx == 0 else hypotheses[0]["hyp_score"],
            best_score=hyp["hyp_score"],
        )
        candidates.append(
            ConstellationCandidateMatch(
                iau_code=const["iau_code"],
                name=const["name"],
                english_meaning=const.get("english_meaning"),
                matched_star_count=hyp["matched_count"],
                total_pattern_stars=hyp["total_pattern_stars"],
                mean_residual_px=hyp["mean_residual_px"],
                estimated_fov_deg=hyp["fov_deg"],
                rotation_deg=hyp["rotation_deg"],
                constellation_match_confidence=match_conf,
                matched_stars=matched_pairs,
                overlay_lines=overlay_lines,
            )
        )

    primary = candidates[0]
    identified = primary.constellation_match_confidence >= 0.68
    if not identified:
        return IdentificationResponse(
            observation_id=observation_id,
            image_quality_score=image_quality_score,
            star_detection_confidence=star_conf,
            constellation_match_confidence=0.0,
            identified=False,
            uncertainty_note=(
                "No constellation matched with sufficient geometric confidence. "
                "Ensure a clear dark starfield with at least 4 bright constellation stars is visible."
            ),
        )

    if best_plate is not None:
        locked_map = {
            m.detection_id: {
                "hip_id": m.hip_id,
                "star_name": m.star_name,
                "apparent_mag": m.apparent_mag,
                "constellation_iau": primary.iau_code,
            }
            for m in primary.matched_stars
        }
        annotate_detected_stars_with_plate(
            detected_stars, best_plate, catalogue_stars, locked_pattern_matches=locked_map
        )
        # Strip non-serializable internal matrices if needed; keep clean dict
        clean_plate = {
            k: v for k, v in best_plate.items() if k not in {"R", "t", "scale_px_per_rad"}
        }
    else:
        clean_plate = None

    uncertainty = (
        f"Matched {primary.matched_star_count}/{primary.total_pattern_stars} pattern stars "
        f"with {primary.mean_residual_px} px mean geometric residual."
    )

    return IdentificationResponse(
        observation_id=observation_id,
        image_quality_score=image_quality_score,
        star_detection_confidence=star_conf,
        constellation_match_confidence=primary.constellation_match_confidence,
        identified=True,
        primary_match=primary,
        alternative_matches=candidates[1:],
        plate_solution=clean_plate,
        uncertainty_note=uncertainty,
    )
