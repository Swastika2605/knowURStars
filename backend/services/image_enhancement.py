"""Scientifically responsible astronomical image enhancement.

Applies classical signal-preserving operations first (background gradient flattening,
bilateral denoising, gentle CLAHE, unsharp masking) with optional PyTorch residual
restoration. Measures centroid drift and new unverified peaks to warn users about
potential enhancement artifacts.
"""

from pathlib import Path
from typing import List, Tuple
import uuid

import cv2
import numpy as np

from backend.config import settings
from backend.models.image_restoration import apply_neural_luminance_restoration
from backend.schemas.image_schema import EnhancementResponse
from backend.services.image_processing import estimate_sky_background
from backend.services.quality_assessment import assess_image_quality
from backend.utils.image_utils import load_image_bgr, to_grayscale_float


def _detect_peak_positions(gray_float: np.ndarray) -> np.ndarray:
    bg = estimate_sky_background(gray_float, kernel_size=35)
    sub = np.maximum(0.0, gray_float - bg)
    dil = cv2.dilate(sub, np.ones((5, 5), np.uint8))
    ys, xs = np.where((sub == dil) & (sub > 0.05))
    if len(xs) == 0:
        return np.empty((0, 2), dtype=np.float32)
    return np.column_stack([xs.astype(np.float32), ys.astype(np.float32)])


def _measure_centroid_drift_and_artifacts(
    orig_bgr: np.ndarray, enh_bgr: np.ndarray
) -> Tuple[float, int]:
    orig_peaks = _detect_peak_positions(to_grayscale_float(orig_bgr))
    enh_peaks = _detect_peak_positions(to_grayscale_float(enh_bgr))

    if len(orig_peaks) == 0 or len(enh_peaks) == 0:
        return 0.0, int(len(enh_peaks))

    drifts: List[float] = []
    unmatched_new_peaks = 0
    for ep in enh_peaks:
        dists = np.linalg.norm(orig_peaks - ep, axis=1)
        min_d = float(dists.min())
        if min_d <= 4.0:
            drifts.append(min_d)
        else:
            unmatched_new_peaks += 1

    mean_drift = round(float(np.mean(drifts)), 3) if drifts else 0.0
    return mean_drift, unmatched_new_peaks


def enhance_night_sky_image(
    observation_id: int,
    original_path: Path,
    original_url: str,
    denoise: bool = True,
    clahe_contrast: bool = True,
    deconvolve_sharpen: bool = True,
    background_flatten: bool = True,
    use_neural_restoration: bool = False,
) -> EnhancementResponse:
    """Enhance an uploaded night-sky photograph while preserving original astrometric integrity."""
    orig_bgr = load_image_bgr(original_path)
    quality_before = assess_image_quality(orig_bgr)

    work = orig_bgr.copy()
    ops: List[str] = []

    if denoise:
        work = cv2.bilateralFilter(work, d=5, sigmaColor=18, sigmaSpace=18)
        ops.append("edge_preserving_bilateral_denoise")

    lab = cv2.cvtColor(work, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)

    if background_flatten:
        l_float = l_ch.astype(np.float32) / 255.0
        bg = estimate_sky_background(l_float, kernel_size=51)
        # Subtract 75% of uneven light-pollution gradient while retaining natural sky floor
        flattened = np.clip(l_float - 0.75 * np.maximum(0.0, bg - np.percentile(bg, 15)), 0.0, 1.0)
        l_ch = (flattened * 255.0).astype(np.uint8)
        ops.append("sky_background_gradient_flattening")

    if clahe_contrast:
        clahe = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(8, 8))
        l_ch = clahe.apply(l_ch)
        ops.append("clahe_luminance_contrast_stretch")

    if use_neural_restoration:
        l_norm = l_ch.astype(np.float32) / 255.0
        restored = apply_neural_luminance_restoration(l_norm)
        l_ch = (restored * 255.0).astype(np.uint8)
        ops.append("pytorch_psf_deconvolution")

    if deconvolve_sharpen:
        gaussian = cv2.GaussianBlur(l_ch, (5, 5), 1.0)
        l_ch = cv2.addWeighted(l_ch, 1.25, gaussian, -0.25, 0)
        ops.append("mild_unsharp_psf_sharpening")

    merged_lab = cv2.merge([l_ch, a_ch, b_ch])
    enhanced_bgr = cv2.cvtColor(merged_lab, cv2.COLOR_LAB2BGR)

    out_name = f"enh_{observation_id}_{uuid.uuid4().hex[:8]}.png"
    out_path = settings.UPLOADS_DIR / "enhanced" / out_name
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_path), enhanced_bgr)

    quality_after = assess_image_quality(enhanced_bgr)
    drift_px, artifact_count = _measure_centroid_drift_and_artifacts(orig_bgr, enhanced_bgr)

    return EnhancementResponse(
        observation_id=observation_id,
        original_image_url=original_url,
        enhanced_image_url=f"/uploads/enhanced/{out_name}",
        operations_applied=ops,
        quality_before=quality_before,
        quality_after=quality_after,
        centroid_drift_px=drift_px,
        scientific_disclaimer=(
            "Original photograph preserved unmodified. Star detection cross-checks enhanced peaks "
            "against original image centroids and flags any unverified enhancement artefacts."
        ),
        artifact_warning_count=artifact_count,
    )
