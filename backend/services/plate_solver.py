"""Astronomical tangent-plane plate solver and pixel-to-celestial coordinate converter."""

import math
from typing import Any, Dict, List, Optional

import numpy as np
from scipy.spatial import cKDTree

from backend.schemas.star_schema import DetectedStar
from backend.utils.coordinate_utils import angular_separation_deg, gnomonic_deproject, gnomonic_project
from data_engineering.transformations.coordinate_transform import celestial_to_unit_vectors


def build_plate_solution(
    hypothesis: Dict[str, Any],
    image_width: int,
    image_height: int,
) -> Dict[str, Any]:
    """Construct tangent-plane plate solution metadata from a verified geometric match."""
    const = hypothesis["constellation"]
    ra0 = float(const["center_ra_deg"])
    dec0 = float(const["center_dec_deg"])
    scale = float(hypothesis["scale_px_per_rad"])
    R = hypothesis["R"]
    t = hypothesis["t"]

    # East-left, North-up sky orientation: cat_arr used (-xi, -eta)
    center_px = np.array([image_width / 2.0, image_height / 2.0])
    xi_eta_center = -(R.T @ (center_px - t)) / scale
    center_ra, center_dec = gnomonic_deproject(
        float(xi_eta_center[0]), float(xi_eta_center[1]), ra0, dec0
    )

    pixel_scale_arcsec = round((1.0 / scale) * (180.0 / math.pi) * 3600.0, 2)
    return {
        "projection": "TAN (Gnomonic)",
        "epoch": "J2000.0",
        "tangent_ra_deg": round(ra0, 5),
        "tangent_dec_deg": round(dec0, 5),
        "image_center_ra_deg": round(center_ra, 4),
        "image_center_dec_deg": round(center_dec, 4),
        "fov_width_deg": hypothesis["fov_deg"],
        "pixel_scale_arcsec_per_px": pixel_scale_arcsec,
        "rotation_deg": hypothesis["rotation_deg"],
        "rms_residual_px": hypothesis["mean_residual_px"],
        "scale_px_per_rad": scale,
        "R": R.tolist(),
        "t": t.tolist(),
    }


def project_sky_point_to_pixel(
    ra_deg: float, dec_deg: float, plate_solution: Dict[str, Any]
) -> Optional[tuple[float, float]]:
    """Project J2000 (RA, Dec) into (x, y) pixel coordinates using a solved plate."""
    proj = gnomonic_project(
        ra_deg,
        dec_deg,
        float(plate_solution["tangent_ra_deg"]),
        float(plate_solution["tangent_dec_deg"]),
    )
    if proj is None:
        return None
    R = np.array(plate_solution["R"], dtype=np.float64)
    t = np.array(plate_solution["t"], dtype=np.float64)
    scale = float(plate_solution["scale_px_per_rad"])
    xy = scale * (R @ np.array([-proj[0], -proj[1]])) + t
    return round(float(xy[0]), 2), round(float(xy[1]), 2)


def annotate_detected_stars_with_plate(
    detected_stars: List[DetectedStar],
    plate_solution: Dict[str, Any],
    catalogue_stars: List[Dict[str, Any]],
    locked_pattern_matches: Optional[Dict[int, Dict[str, Any]]] = None,
    match_radius_deg: Optional[float] = None,
) -> List[DetectedStar]:
    """Convert pixel detections to J2000 (RA, Dec) and perform strict 1-to-1 catalogue matching.

    1. Locks in verified constellation pattern stars first so anchor stars (e.g. Megrez, Dubhe)
       cannot be overwritten by fainter background stars.
    2. Computes adaptive angular tolerance from plate pixel scale (~4.5 px, capped at 0.32 deg)
       to prevent road/horizon artefacts from matching distant catalogue stars.
    3. Enforces strict 1-to-1 greedy assignment so no catalogue star ID is ever assigned twice.
    """
    ra0 = float(plate_solution["tangent_ra_deg"])
    dec0 = float(plate_solution["tangent_dec_deg"])
    scale = float(plate_solution["scale_px_per_rad"])
    R = np.array(plate_solution["R"], dtype=np.float64)
    t = np.array(plate_solution["t"], dtype=np.float64)

    # Adaptive angular search radius (~4.5 pixels in degrees, bounded to [0.12, 0.32] deg)
    if match_radius_deg is None:
        px_scale_deg = float(plate_solution.get("pixel_scale_arcsec_per_px", 150.0)) / 3600.0
        match_radius_deg = min(0.32, max(0.12, 4.5 * px_scale_deg))

    # Project all detected stars onto J2000 sky coordinates
    for ds in detected_stars:
        px_vec = np.array([ds.x, ds.y], dtype=np.float64)
        xi_eta = -(R.T @ (px_vec - t)) / scale
        ra_deg, dec_deg = gnomonic_deproject(float(xi_eta[0]), float(xi_eta[1]), ra0, dec0)
        ds.ra_deg = round(ra_deg, 5)
        ds.dec_deg = round(dec_deg, 5)

    used_det_ids: set[int] = set()
    used_cat_indices: set[int] = set()
    used_hip_ids: set[int] = set()

    # Map HIP ID -> catalogue index for enrichment of locked constellation stars
    hip_to_cat_idx = {
        int(c["hip_id"]): idx
        for idx, c in enumerate(catalogue_stars)
        if c.get("hip_id") is not None
    } if catalogue_stars else {}

    # 1. Always lock in constellation pattern stars first (1-to-1), even if warehouse cache is empty
    if locked_pattern_matches:
        for ds in detected_stars:
            pm = locked_pattern_matches.get(ds.detection_id)
            if not pm:
                continue
            hip = int(pm["hip_id"])
            cat_idx = hip_to_cat_idx.get(hip)
            ds.confirmed_hip_id = hip
            ds.confirmed_name = pm["star_name"]
            ds.apparent_mag = float(pm["apparent_mag"])
            ds.constellation_iau = pm.get("constellation_iau")
            if cat_idx is not None:
                c = catalogue_stars[cat_idx]
                ds.confirmed_catalogue_star_id = c.get("star_id")
                ds.confirmed_gaia_source_id = c.get("gaia_source_id")
                used_cat_indices.add(cat_idx)
            used_det_ids.add(ds.detection_id)
            used_hip_ids.add(hip)

    if not catalogue_stars:
        return detected_stars

    # 2. Build KD-Tree for remaining unlinked detections -> strict 1-to-1 greedy assignment
    cat_vecs = celestial_to_unit_vectors(
        np.array([float(s["ra_deg"]) for s in catalogue_stars]),
        np.array([float(s["dec_deg"]) for s in catalogue_stars]),
    )
    cat_tree = cKDTree(cat_vecs)
    chord_limit = 2.0 * math.sin(math.radians(match_radius_deg) / 2.0)

    candidate_edges: List[tuple[float, int, int]] = []
    for det_idx, ds in enumerate(detected_stars):
        if ds.detection_id in used_det_ids or ds.ra_deg is None or ds.dec_deg is None:
            continue
        vec = celestial_to_unit_vectors(np.array([ds.ra_deg]), np.array([ds.dec_deg]))[0]
        for cat_idx in cat_tree.query_ball_point(vec, r=chord_limit):
            if cat_idx in used_cat_indices:
                continue
            c = catalogue_stars[cat_idx]
            if c.get("hip_id") is not None and int(c["hip_id"]) in used_hip_ids:
                continue
            sep = angular_separation_deg(ds.ra_deg, ds.dec_deg, float(c["ra_deg"]), float(c["dec_deg"]))
            if sep > match_radius_deg:
                continue
            mag = float(c["apparent_mag"]) if c.get("apparent_mag") is not None else 6.8
            # Slight tie-breaker favoring brighter stars at comparable angular separation
            priority_cost = sep + max(0.0, mag - 2.0) * 0.012
            candidate_edges.append((priority_cost, det_idx, cat_idx))

    candidate_edges.sort(key=lambda item: item[0])

    for _cost, det_idx, cat_idx in candidate_edges:
        ds = detected_stars[det_idx]
        if ds.detection_id in used_det_ids or cat_idx in used_cat_indices:
            continue
        c = catalogue_stars[cat_idx]
        hip = int(c["hip_id"]) if c.get("hip_id") is not None else None
        if hip is not None and hip in used_hip_ids:
            continue

        used_det_ids.add(ds.detection_id)
        used_cat_indices.add(cat_idx)
        if hip is not None:
            used_hip_ids.add(hip)

        ds.confirmed_catalogue_star_id = c.get("star_id")
        ds.confirmed_name = c.get("canonical_name")
        ds.confirmed_hip_id = hip
        ds.confirmed_gaia_source_id = c.get("gaia_source_id")
        ds.apparent_mag = c.get("apparent_mag")
        ds.constellation_iau = c.get("constellation_iau")

    return detected_stars
