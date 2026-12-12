"""Geometric triangle-based asterism pattern matching and 2D similarity alignment."""

import itertools
import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from scipy.spatial import cKDTree

from backend.schemas.star_schema import DetectedStar
from backend.utils.coordinate_utils import gnomonic_project


def _triangle_invariant(
    p1: np.ndarray, p2: np.ndarray, p3: np.ndarray
) -> Optional[Tuple[float, float, float, Tuple[int, int, int]]]:
    """Compute scale- and rotation-invariant triangle side ratios (s1/s3, s2/s3)."""
    d12 = float(np.linalg.norm(p1 - p2))
    d23 = float(np.linalg.norm(p2 - p3))
    d31 = float(np.linalg.norm(p3 - p1))
    sides = sorted([(d12, 2), (d23, 0), (d31, 1)], key=lambda x: x[0])
    s1, s2, s3 = sides[0][0], sides[1][0], sides[2][0]
    if s3 < 1e-6 or s1 / s3 < 0.08:
        return None
    area2 = abs((p2[0] - p1[0]) * (p3[1] - p1[1]) - (p2[1] - p1[1]) * (p3[0] - p1[0]))
    if area2 / (s3 * s3) < 0.05:
        return None
    order = (sides[0][1], sides[1][1], sides[2][1])
    return (s1 / s3, s2 / s3, s3, order)


def fit_similarity_transform(
    src_pts: np.ndarray, dst_pts: np.ndarray, allow_reflection: bool = False
) -> Tuple[float, np.ndarray, np.ndarray]:
    """Fit 2D similarity transform (optionally allowing reflection for front-camera mirrors): dst ≈ scale * R @ src + t."""
    src_mean = src_pts.mean(axis=0)
    dst_mean = dst_pts.mean(axis=0)
    src_c = src_pts - src_mean
    dst_c = dst_pts - dst_mean

    norm_src = float(np.sum(src_c**2))
    if norm_src < 1e-12:
        return 1.0, np.eye(2), dst_mean

    H = src_c.T @ dst_c
    U, S, Vt = np.linalg.svd(H)
    raw_det = np.linalg.det(Vt.T @ U.T)
    if allow_reflection:
        D = np.eye(2)
        R = Vt.T @ D @ U.T
        scale = float(np.sum(S) / norm_src)
    else:
        sign = 1.0 if raw_det >= 0 else -1.0
        D = np.diag([1.0, sign])
        R = Vt.T @ D @ U.T
        scale = float(np.sum(S * np.array([1.0, sign])) / norm_src)
    scale = max(1e-6, scale)
    t = dst_mean - scale * (R @ src_mean)
    return scale, R, t


def match_constellation_pattern(
    detected_stars: List[DetectedStar],
    constellation: Dict[str, Any],
    image_width: int,
    image_height: int,
    top_k_detected: int = 14,
    triangle_tol: float = 0.022,
) -> Optional[Dict[str, Any]]:
    """Match detected image stars against a constellation's J2000 gnomonic pattern."""
    key_stars = constellation.get("key_stars", [])
    if len(key_stars) < 3 or len(detected_stars) < 3:
        return None

    ra0 = float(constellation["center_ra_deg"])
    dec0 = float(constellation["center_dec_deg"])

    cat_pts: List[np.ndarray] = []
    valid_cat_stars: List[Dict[str, Any]] = []
    for ks in key_stars:
        proj = gnomonic_project(float(ks["ra_deg"]), float(ks["dec_deg"]), ra0, dec0)
        if proj is not None:
            # East-left, North-up sky orientation matches standard camera view
            cat_pts.append(np.array([-proj[0], -proj[1]], dtype=np.float64))
            valid_cat_stars.append(ks)

    if len(cat_pts) < 3:
        return None

    cat_arr = np.vstack(cat_pts)

    # Build triangle feature index for catalogue pattern
    cat_feats = []
    cat_tri_indices = []
    for i, j, k in itertools.combinations(range(len(cat_arr)), 3):
        inv = _triangle_invariant(cat_arr[i], cat_arr[j], cat_arr[k])
        if inv is None:
            continue
        r1, r2, _, order = inv
        orig_idx = [i, j, k]
        ordered_cat = (orig_idx[order[0]], orig_idx[order[1]], orig_idx[order[2]])
        cat_feats.append([r1, r2])
        cat_tri_indices.append(ordered_cat)

    if not cat_feats:
        return None

    cat_tree = cKDTree(np.array(cat_feats))

    # Brightest detections carry the main constellation skeleton; restrict pattern tree to bright stars
    # so dense background texture noise cannot form bogus constellation matches
    sorted_det = sorted(detected_stars, key=lambda s: s.flux, reverse=True)
    bright_det = sorted_det[:top_k_detected]
    match_pool = sorted_det[: max(top_k_detected, 45)]
    det_arr = np.array([[s.x, s.y] for s in bright_det], dtype=np.float64)
    pool_arr = np.array([[s.x, s.y] for s in match_pool], dtype=np.float64)
    det_tree = cKDTree(pool_arr)
    flux_ranks = {s.detection_id: rank for rank, s in enumerate(sorted_det)}

    diag = math.hypot(image_width, image_height)
    # Candidate stars can include noise peaks; keep the catalogue association radius tight.
    match_radius_px = max(5.0, 0.008 * diag)
    min_pattern_span_px = 0.18 * min(image_width, image_height)

    best_hypothesis: Optional[Dict[str, Any]] = None
    best_score = -1e9

    for i, j, k in itertools.combinations(range(len(det_arr)), 3):
        inv = _triangle_invariant(det_arr[i], det_arr[j], det_arr[k])
        if inv is None:
            continue
        r1, r2, s3_px, order = inv
        if s3_px < 0.08 * diag:
            continue

        orig_idx = [i, j, k]
        ordered_det = (orig_idx[order[0]], orig_idx[order[1]], orig_idx[order[2]])

        hit_indices = cat_tree.query_ball_point([r1, r2], r=triangle_tol)
        for c_hit in hit_indices[:4]:
            c_idx = cat_tri_indices[c_hit]
            src_tri = cat_arr[list(c_idx)]
            dst_tri = det_arr[list(ordered_det)]
            scale, R, t = fit_similarity_transform(src_tri, dst_tri)

            fov_deg = math.degrees(2.0 * math.atan2(image_width / 2.0, scale))
            if not (6.0 <= fov_deg <= 95.0):
                continue

            proj_cat = scale * (cat_arr @ R.T) + t
            matched_pairs: List[Dict[str, Any]] = []
            used_det = set()

            for cat_i, px_pt in enumerate(proj_cat):
                if not (
                    -0.08 * image_width <= px_pt[0] <= 1.08 * image_width
                    and -0.08 * image_height <= px_pt[1] <= 1.08 * image_height
                ):
                    continue
                dist, det_i = det_tree.query(px_pt)
                if dist <= match_radius_px and int(det_i) not in used_det:
                    used_det.add(int(det_i))
                    ds = match_pool[int(det_i)]
                    ks = valid_cat_stars[cat_i]
                    matched_pairs.append(
                        {
                            "cat_idx": cat_i,
                            "detection_id": ds.detection_id,
                            "pixel_x": ds.x,
                            "pixel_y": ds.y,
                            "hip_id": int(ks["hip"]),
                            "star_name": ks["name"],
                            "ra_deg": float(ks["ra_deg"]),
                            "dec_deg": float(ks["dec_deg"]),
                            "apparent_mag": float(ks["mag"]),
                            "residual_px": round(float(dist), 2),
                        }
                    )

            # Three points can define a transform but are too easy to match by chance.
            # Require at least 4 stars (4/4 for 4-star patterns, and >=4 & >=60% for larger ones).
            min_required = min(4, len(valid_cat_stars))
            min_required = max(min_required, math.ceil(0.60 * len(valid_cat_stars)))
            if len(matched_pairs) < min_required:
                continue

            # Reject cramped edge noise clusters and flat 1D collinear horizon/rooftop lines
            xs_m = [m["pixel_x"] for m in matched_pairs]
            ys_m = [m["pixel_y"] for m in matched_pairs]
            span_x = max(xs_m) - min(xs_m)
            span_y = max(ys_m) - min(ys_m)
            if max(span_x, span_y) < min_pattern_span_px:
                continue

            pts_m = np.array([[m["pixel_x"], m["pixel_y"]] for m in matched_pairs], dtype=np.float64)
            pts_mc = pts_m - pts_m.mean(axis=0)
            _, sv_m, _ = np.linalg.svd(pts_mc)
            if sv_m[0] <= 1e-6 or (sv_m[1] / sv_m[0]) < 0.08:
                continue

            # Refine similarity transform on all matched pairs
            refined_src = cat_arr[[m["cat_idx"] for m in matched_pairs]]
            refined_dst = np.array([[m["pixel_x"], m["pixel_y"]] for m in matched_pairs])
            scale_r, R_r, t_r = fit_similarity_transform(refined_src, refined_dst)
            pred_r = scale_r * (refined_src @ R_r.T) + t_r
            res_r = np.linalg.norm(pred_r - refined_dst, axis=1)
            mean_res = float(res_r.mean())
            if mean_res > min(0.40 * match_radius_px, max(2.5, 0.005 * diag)):
                continue

            for m, rval in zip(matched_pairs, res_r):
                m["residual_px"] = round(float(rval), 2)

            fov_deg_r = round(math.degrees(2.0 * math.atan2(image_width / 2.0, scale_r)), 2)
            rot_deg = round(math.degrees(math.atan2(R_r[1, 0], R_r[0, 0])), 2)

            # Brightness alignment: matched stars should appear among the brighter detections
            avg_rank = float(np.mean([flux_ranks[m["detection_id"]] for m in matched_pairs]))
            bright_bonus = max(0.0, 1.0 - avg_rank / max(1.0, len(bright_det)))

            coverage = len(matched_pairs) / float(len(valid_cat_stars))
            norm_res = mean_res / match_radius_px
            hyp_score = coverage * 7.0 + bright_bonus * 2.5 - norm_res * 4.5 + len(matched_pairs) * 0.25

            if hyp_score > best_score:
                best_score = hyp_score
                best_hypothesis = {
                    "constellation": constellation,
                    "matched_stars": matched_pairs,
                    "matched_count": len(matched_pairs),
                    "total_pattern_stars": len(valid_cat_stars),
                    "mean_residual_px": round(mean_res, 2),
                    "scale_px_per_rad": float(scale_r),
                    "R": R_r,
                    "t": t_r,
                    "fov_deg": fov_deg_r,
                    "rotation_deg": rot_deg,
                    "hyp_score": round(hyp_score, 3),
                }

    return best_hypothesis
