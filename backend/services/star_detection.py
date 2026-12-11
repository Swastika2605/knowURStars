"""Star detection service using background subtraction, local maxima, and sub-pixel centroiding."""

import math
from typing import List, Optional, Tuple

import cv2
import numpy as np

from backend.models.star_detection_model import evaluate_psf_symmetry
from backend.schemas.star_schema import DetectedStar
from backend.services.image_processing import (
    compute_gradient_fields,
    compute_structural_edge_mask,
    estimate_noise_mad,
    estimate_sky_background,
    is_isolated_point_source,
)
from backend.utils.image_utils import to_grayscale_float


def detect_star_candidates(
    img_bgr: np.ndarray,
    max_candidates: int = 250,
    min_separation_px: int = 6,
    snr_threshold: float = 4.0,
    original_bgr: Optional[np.ndarray] = None,
) -> Tuple[List[DetectedStar], float]:
    """Detect candidate point-like stars and compute sub-pixel centroids, flux, SNR, and FWHM.

    If original_bgr is provided (when running on an enhanced image), candidates without
    a matching peak within 4 px in the original image are flagged as enhancement artefact risks.
    """
    gray = to_grayscale_float(img_bgr)
    h, w = gray.shape
    noise_sigma = max(estimate_noise_mad(gray), 0.004)
    gx, gy = compute_gradient_fields(gray)
    long_edge_mask, _ = compute_structural_edge_mask(gray)
    bg = estimate_sky_background(gray, kernel_size=45)
    sub = np.maximum(0.0, gray - bg)

    # Slight smoothing suppresses isolated single-pixel hot noise before peak finding
    smooth = cv2.GaussianBlur(sub, (3, 3), 0.7)
    k = max(3, (min_separation_px // 2) * 2 + 1)
    dilated = cv2.dilate(smooth, np.ones((k, k), np.uint8))

    thresh = max(0.025, snr_threshold * noise_sigma)
    ys, xs = np.where((smooth == dilated) & (smooth > thresh))

    if len(xs) == 0:
        return [], noise_sigma

    # Sort descending by peak residual intensity
    peak_vals = smooth[ys, xs]
    order = np.argsort(peak_vals)[::-1]

    orig_sub: Optional[np.ndarray] = None
    if original_bgr is not None:
        orig_gray = to_grayscale_float(original_bgr)
        orig_bg = estimate_sky_background(orig_gray, kernel_size=45)
        orig_sub = np.maximum(0.0, orig_gray - orig_bg)

    candidates: List[DetectedStar] = []
    accepted_coords: List[Tuple[float, float]] = []

    for idx in order:
        py, px = int(ys[idx]), int(xs[idx])
        if py < 7 or py >= h - 7 or px < 7 or px >= w - 7:
            continue

        if not is_isolated_point_source(gray, gx, gy, py, px, noise_sigma, long_edge_mask=long_edge_mask):
            continue

        # Enforce minimum separation between nearby detections
        if any(math.hypot(px - ax, py - ay) < min_separation_px for ax, ay in accepted_coords):
            continue

        patch = sub[py - 4 : py + 5, px - 4 : px + 5]
        # Intensity-weighted sub-pixel centroid
        yy, xx = np.mgrid[py - 4 : py + 5, px - 4 : px + 5]
        weights = np.maximum(0.0, patch - np.percentile(patch, 20))
        flux = float(weights.sum())
        if flux <= 1e-6:
            continue

        cx = float((weights * xx).sum() / flux)
        cy = float((weights * yy).sum() / flux)

        # Estimate second moments -> FWHM and roundness
        dx = xx - cx
        dy = yy - cy
        mxx = float((weights * dx * dx).sum() / flux)
        myy = float((weights * dy * dy).sum() / flux)
        sigma_est = max(0.4, math.sqrt(0.5 * (mxx + myy)))
        fwhm_px = round(2.3548 * sigma_est, 2)

        psf_patch = sub[max(0, py - 5) : min(h, py + 6), max(0, px - 5) : min(w, px + 6)]
        roundness = evaluate_psf_symmetry(psf_patch)

        peak_val = float(sub[py, px])
        snr = round(peak_val / noise_sigma, 2)
        rel_mag = round(-2.5 * math.log10(max(flux, 1e-5)), 3)

        artifact_risk = False
        if orig_sub is not None:
            orig_patch = orig_sub[max(0, py - 4) : min(h, py + 5), max(0, px - 4) : min(w, px + 5)]
            if float(orig_patch.max()) < max(0.015, 2.5 * noise_sigma):
                artifact_risk = True

        accepted_coords.append((cx, cy))
        candidates.append(
            DetectedStar(
                detection_id=len(candidates) + 1,
                x=round(cx, 2),
                y=round(cy, 2),
                flux=round(flux, 4),
                peak_intensity=round(peak_val, 4),
                snr=snr,
                fwhm_px=fwhm_px,
                roundness=roundness,
                estimated_rel_mag=rel_mag,
                is_enhancement_artifact_risk=artifact_risk,
            )
        )
        if len(candidates) >= max_candidates:
            break

    return candidates, noise_sigma
