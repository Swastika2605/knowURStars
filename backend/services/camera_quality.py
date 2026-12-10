"""Live camera quality monitoring for real-time sky exploration."""

from typing import Any, Dict, List, Optional
import cv2
import numpy as np

from backend.services.quality_assessment import assess_image_quality
from backend.utils.image_utils import to_grayscale_float


def analyze_live_frame_quality(
    frame_bgr: np.ndarray,
    previous_gray_small: Optional[np.ndarray] = None,
) -> tuple[Dict[str, Any], np.ndarray]:
    """Evaluate live camera frame suitability, camera motion, and lens obstruction.

    Returns (quality_summary_dict, current_small_gray_for_next_motion_check).
    """
    report = assess_image_quality(frame_bgr)
    gray_small = cv2.resize(to_grayscale_float(frame_bgr), (160, 120), interpolation=cv2.INTER_AREA)

    alerts: List[str] = []
    motion_score = 0.0
    if previous_gray_small is not None and previous_gray_small.shape == gray_small.shape:
        diff = float(np.mean(np.abs(gray_small - previous_gray_small)))
        motion_score = round(diff, 4)
        if diff > 0.055:
            alerts.append("Hold your device steady.")

    # Lens obstruction check: very low variance + very dark or uniform frame
    std_val = float(np.std(gray_small))
    mean_val = float(np.mean(gray_small))
    if std_val < 0.012 and mean_val < 0.08:
        alerts.append("Check whether your camera lens is obstructed.")

    issue_set = set(report.issues)
    if "not_night_sky" in issue_set:
        alerts.append("Point camera at a dark night sky.")
    if "mild_blur" in issue_set or "severe_blur" in issue_set:
        alerts.append("The image appears blurry.")
    if "bright_sky_background" in issue_set or "overexposed_sky" in issue_set:
        alerts.append("The sky may be too bright.")
        alerts.append("Try a darker location.")
    if "few_stars_visible" in issue_set or "insufficient_stars" in issue_set:
        alerts.append("Too few stars are visible.")
    if "slight_motion_trail" in issue_set or "motion_blur_trails" in issue_set:
        if "Hold your device steady." not in alerts:
            alerts.append("Hold your device steady.")

    # Pause unreliable identification when frame conditions deteriorate severely
    identification_paused = (
        report.verdict == "unsuitable"
        or "Check whether your camera lens is obstructed." in alerts
        or motion_score > 0.085
    )

    return {
        "quality_score": report.quality_score,
        "verdict": report.verdict,
        "motion_delta": motion_score,
        "alerts": alerts,
        "identification_paused": identification_paused,
        "metrics": [m.model_dump() for m in report.metrics],
    }, gray_small
