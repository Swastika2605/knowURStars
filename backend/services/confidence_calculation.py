"""Separate confidence estimators for star detection and constellation matching."""

from typing import List, Optional
import numpy as np
from backend.schemas.star_schema import DetectedStar


def compute_star_detection_confidence(
    filtered_stars: List[DetectedStar],
    rejected_count: int,
) -> float:
    """Estimate [0, 1] confidence in detected star quality (independent of image quality & constellation ID)."""
    if not filtered_stars:
        return 0.0
    median_snr = float(np.median([s.snr for s in filtered_stars]))
    median_round = float(np.median([s.roundness for s in filtered_stars]))
    total = len(filtered_stars) + rejected_count
    retention = len(filtered_stars) / float(max(1, total))

    snr_term = min(1.0, median_snr / 18.0)
    count_term = min(1.0, len(filtered_stars) / 14.0)
    conf = 0.35 * snr_term + 0.30 * median_round + 0.20 * retention + 0.15 * count_term
    return round(float(max(0.0, min(1.0, conf))), 3)


def compute_constellation_match_confidence(
    matched_count: int,
    total_pattern_stars: int,
    mean_residual_px: float,
    image_diag_px: float,
    second_best_score: Optional[float] = None,
    best_score: Optional[float] = None,
) -> float:
    """Estimate [0, 1] geometric pattern-matching confidence (kept strictly separate from image quality)."""
    if matched_count < 3 or total_pattern_stars <= 0:
        return 0.0

    coverage = min(1.0, matched_count / float(total_pattern_stars))
    rel_res = mean_residual_px / max(1.0, 0.025 * image_diag_px)
    geom_tightness = max(0.0, 1.0 - rel_res)

    margin_bonus = 0.15
    if best_score is not None and second_best_score is not None and best_score > 0:
        gap = max(0.0, best_score - second_best_score) / max(1.0, best_score)
        margin_bonus = 0.15 * min(1.0, gap * 2.0)

    conf = 0.50 * coverage + 0.35 * geom_tightness + margin_bonus
    return round(float(max(0.0, min(1.0, conf))), 3)
