"""False-detection filtering for candidate star detections."""

from typing import List, Tuple
from backend.schemas.star_schema import DetectedStar


def filter_star_candidates(
    candidates: List[DetectedStar],
    min_snr: float = 4.5,
    min_roundness: float = 0.32,
    max_fwhm_px: float = 12.0,
) -> Tuple[List[DetectedStar], int]:
    """Filter hot pixels, linear edge artefacts, and low-SNR noise spikes.

    Returns (filtered_stars, rejected_count).
    """
    filtered: List[DetectedStar] = []
    rejected = 0

    for star in candidates:
        if star.snr < min_snr:
            rejected += 1
            continue
        if star.roundness < min_roundness:
            rejected += 1
            continue
        if star.fwhm_px < 0.8 or star.fwhm_px > max_fwhm_px:
            rejected += 1
            continue
        filtered.append(star)

    # Re-number detection_id sequentially for clean indexing
    for idx, star in enumerate(filtered, start=1):
        star.detection_id = idx

    return filtered, rejected
