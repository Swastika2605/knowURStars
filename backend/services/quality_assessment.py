"""Scientifically grounded night-sky image quality assessment.

Measures stellar PSF FWHM sharpness, MAD sensor noise, background brightness,
star-to-sky contrast (noise-adjusted P99.98 - P50), star visibility, and PSF anisotropy.
"""

import json
import math
from typing import Dict, List, Tuple

import cv2
import numpy as np

from backend.config import settings
from backend.schemas.image_schema import ImageQualityReport, QualityMetricDetail
from backend.services.image_processing import (
    compute_gradient_fields,
    compute_structural_edge_mask,
    estimate_noise_mad,
    estimate_sky_background,
    is_isolated_point_source,
)
from backend.utils.image_utils import resize_for_processing, to_grayscale_float


def _load_calibrated_thresholds() -> Dict[str, float]:
    cal_file = settings.STORAGE_ROOT / "reports" / "quality_calibration.json"
    if cal_file.exists():
        try:
            return json.loads(cal_file.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "min_width_px": 480.0,
        "min_height_px": 360.0,
        "fwhm_good_max_px": 5.2,
        "fwhm_poor_min_px": 8.5,
        "noise_sigma_good": 0.025,
        "noise_sigma_poor": 0.050,
        "bg_brightness_max_good": 0.30,
        "bg_brightness_poor": 0.48,
        "contrast_min_good": 0.30,
        "contrast_min_poor": 0.12,
        "min_star_peaks_good": 6.0,
        "motion_anisotropy_max": 2.3,
    }


def _analyze_star_psfs(
    gray_float: np.ndarray, noise_sigma: float, long_edge_mask: np.ndarray | None = None
) -> Tuple[int, float, float]:
    """Count true isolated point sources and measure median PSF FWHM (px) and motion anisotropy."""
    if long_edge_mask is None:
        long_edge_mask, _ = compute_structural_edge_mask(gray_float)
    gx, gy = compute_gradient_fields(gray_float)
    bg = estimate_sky_background(gray_float, kernel_size=41)
    sub = np.maximum(0.0, gray_float - bg)
    threshold = max(0.04, 5.0 * max(noise_sigma, 0.005))

    smooth = cv2.GaussianBlur(sub, (3, 3), 0.7)
    dilated = cv2.dilate(smooth, np.ones((7, 7), np.uint8))
    peaks_mask = (smooth == dilated) & (smooth > threshold)
    raw_ys, raw_xs = np.where(peaks_mask)

    eff_noise = max(noise_sigma, 0.004)
    valid_coords: List[Tuple[int, int]] = []
    for y, x in zip(raw_ys, raw_xs):
        py, px = int(y), int(x)
        if not is_isolated_point_source(
            gray_float, gx, gy, py, px, eff_noise, long_edge_mask=long_edge_mask
        ):
            continue
        if any(math.hypot(px - ax, py - ay) < 6 for ay, ax in valid_coords):
            continue
        valid_coords.append((py, px))
    peak_count = len(valid_coords)

    if peak_count == 0:
        return 0, 12.0, 1.0

    ys = np.array([pt[0] for pt in valid_coords])
    xs = np.array([pt[1] for pt in valid_coords])
    vals = smooth[ys, xs]
    top_idx = np.argsort(vals)[::-1][:12]
    fwhms: List[float] = []
    ratios: List[float] = []
    h, w = sub.shape

    for idx in top_idx:
        py, px = int(ys[idx]), int(xs[idx])
        if py < 7 or py >= h - 7 or px < 7 or px >= w - 7:
            continue
        patch = sub[py - 6 : py + 7, px - 6 : px + 7]
        weights = np.maximum(0.0, patch - max(float(np.percentile(patch, 20)), 1.5 * noise_sigma))
        total = float(weights.sum())
        if total <= 1e-6:
            continue
        yy, xx = np.mgrid[-6:7, -6:7]
        mxx = float((weights * xx * xx).sum() / total)
        myy = float((weights * yy * yy).sum() / total)
        mxy = float((weights * xx * yy).sum() / total)
        sigma_est = max(0.4, math.sqrt(0.5 * (mxx + myy)))
        fwhms.append(2.3548 * sigma_est)

        disc = max(0.0, (mxx - myy) ** 2 + 4.0 * mxy * mxy) ** 0.5
        lam1 = 0.5 * (mxx + myy + disc)
        lam2 = max(1e-5, 0.5 * (mxx + myy - disc))
        ratios.append((lam1 / lam2) ** 0.5)

    median_fwhm = float(np.median(fwhms)) if fwhms else 12.0
    anisotropy = float(np.median(ratios)) if ratios else 1.0
    return peak_count, round(median_fwhm, 2), round(anisotropy, 3)


def is_night_sky_image(img_bgr: np.ndarray) -> Tuple[bool, float, float]:
    """Require dark-sky radiometry plus a distributed, point-like stellar field.

    Darkness alone is insufficient: valid isolated peaks must span a two-dimensional
    area of the frame, rejecting many horizon-light, wire, and dark-texture patterns.
    Returns (is_night_sky, bg_median, dark_sky_fraction).
    """
    work_bgr, _ = resize_for_processing(img_bgr, max_dim=800)
    gray = to_grayscale_float(work_bgr)
    bg_median = float(np.median(gray))
    dark_sky_fraction = float((gray < 0.45).mean())
    bg_est = estimate_sky_background(gray, kernel_size=41)
    bright_clutter_fraction = float((np.maximum(0.0, gray - bg_est) > 0.08).mean())
    long_edge_mask, long_edge_fraction = compute_structural_edge_mask(gray)
    noise_sigma = max(estimate_noise_mad(gray), 0.004)

    # A few bright pixels along a roof or wire do not establish a usable star field.
    # Require at least four isolated point sources with meaningful spread in both axes.
    gx, gy = compute_gradient_fields(gray)
    bg_subtracted = np.maximum(0.0, gray - bg_est)
    smooth = cv2.GaussianBlur(bg_subtracted, (3, 3), 0.7)
    dilated = cv2.dilate(smooth, np.ones((7, 7), np.uint8))
    ys, xs = np.where((smooth == dilated) & (smooth > max(0.04, 5.0 * noise_sigma)))
    field_points: List[Tuple[int, int]] = []
    for y, x in zip(ys, xs):
        py, px = int(y), int(x)
        if not is_isolated_point_source(
            gray, gx, gy, py, px, noise_sigma, long_edge_mask=long_edge_mask
        ):
            continue
        if any(math.hypot(px - ax, py - ay) < 6 for ay, ax in field_points):
            continue
        field_points.append((py, px))
    if len(field_points) >= 4:
        field_xy = np.asarray([(x, y) for y, x in field_points], dtype=np.float32)
        centered = field_xy - field_xy.mean(axis=0)
        singular_values = np.linalg.svd(centered, compute_uv=False)
        distributed_field = (
            float(np.ptp(field_xy[:, 0])) >= 0.10 * gray.shape[1]
            and float(np.ptp(field_xy[:, 1])) >= 0.10 * gray.shape[0]
            and singular_values[0] > 0
            and singular_values[1] / singular_values[0] >= 0.10
        )
    else:
        distributed_field = False
    is_sky = (
        bg_median <= 0.38
        and dark_sky_fraction >= 0.20
        and bright_clutter_fraction <= 0.18
        and long_edge_fraction <= 0.050
        and len(field_points) >= 4
        and distributed_field
    )
    return is_sky, bg_median, dark_sky_fraction


def assess_image_quality(img_bgr: np.ndarray) -> ImageQualityReport:
    """Assess night-sky photograph quality across 7 astronomical CV dimensions."""
    orig_h, orig_w = img_bgr.shape[:2]
    work_bgr, _ = resize_for_processing(img_bgr, max_dim=1400)
    gray = to_grayscale_float(work_bgr)
    thr = _load_calibrated_thresholds()

    # 1. Resolution
    res_ok = orig_w >= thr["min_width_px"] and orig_h >= thr["min_height_px"]

    # 2. Sensor noise (MAD sigma)
    noise_sigma = estimate_noise_mad(gray)

    # 3. Sky brightness, dark-sky fraction, sparse-star clutter check & structural contour check
    bg_median = float(np.median(gray))
    dark_sky_fraction = float((gray < 0.45).mean())
    bg_est = estimate_sky_background(gray, kernel_size=41)
    bright_clutter_fraction = float((np.maximum(0.0, gray - bg_est) > 0.08).mean())
    sat_fraction = float((gray >= 0.98).mean())
    long_edge_mask, long_edge_fraction = compute_structural_edge_mask(gray)
    is_not_night_sky = (
        bg_median > 0.38
        or dark_sky_fraction < 0.20
        or bright_clutter_fraction > 0.18
        or long_edge_fraction > 0.050
    )

    # 4. Star-to-sky dynamic contrast (peak star prominence above sky minus noise floor)
    p9998 = float(np.percentile(gray, 99.98))
    contrast = max(0.0, (p9998 - bg_median) - 3.0 * noise_sigma)

    # 5. Star visibility, 6. PSF FWHM sharpness, 7. Motion blur anisotropy
    star_peaks, median_fwhm, anisotropy = _analyze_star_psfs(
        gray, noise_sigma, long_edge_mask=long_edge_mask
    )

    metrics: List[QualityMetricDetail] = []
    issues: List[str] = []
    recommendations: List[str] = []
    subscores: List[float] = []

    # Resolution
    res_status = "good" if res_ok else "poor"
    subscores.append(100.0 if res_ok else 35.0)
    metrics.append(
        QualityMetricDetail(
            name="Resolution",
            value=round(float(orig_w * orig_h / 1e6), 2),
            unit="MP",
            status=res_status,
            threshold_basis=f"Minimum {int(thr['min_width_px'])}x{int(thr['min_height_px'])} px for astrometric pattern triangles",
        )
    )
    if not res_ok:
        issues.append("low_resolution")
        recommendations.append("Use a higher resolution setting on your camera.")

    # Sharpness via PSF FWHM
    if not is_not_night_sky and star_peaks >= 2 and median_fwhm <= thr["fwhm_good_max_px"]:
        sharp_status, sharp_score = "good", 100.0
    elif not is_not_night_sky and star_peaks >= 2 and median_fwhm <= thr["fwhm_poor_min_px"]:
        sharp_status, sharp_score = "warning", 58.0
        issues.append("mild_blur")
        recommendations.append("Focus manually to infinity and stabilize camera with a tripod.")
    else:
        sharp_status, sharp_score = "poor", 20.0
        issues.append("severe_blur")
        if not is_not_night_sky:
            recommendations.append("Stars appear defocused or blurred; refocus on a bright star before capturing.")
    subscores.append(sharp_score)
    metrics.append(
        QualityMetricDetail(
            name="Star PSF Sharpness (FWHM)",
            value=median_fwhm,
            unit="px",
            status=sharp_status,
            threshold_basis="Compact stellar FWHM <= 5.2 px indicates crisp optical focus",
        )
    )

    # Noise
    if noise_sigma <= thr["noise_sigma_good"]:
        noise_status, noise_score = "good", 100.0
    elif noise_sigma <= thr["noise_sigma_poor"]:
        noise_status, noise_score = "warning", 60.0
        issues.append("moderate_noise")
        recommendations.append("Lower ISO slightly or apply noise reduction enhancement.")
    else:
        noise_status, noise_score = "poor", 20.0
        issues.append("high_noise")
        recommendations.append("High sensor noise may mask faint stars; reduce ISO or stack frames.")
    subscores.append(noise_score)
    metrics.append(
        QualityMetricDetail(
            name="Sensor Noise (MAD σ)",
            value=round(noise_sigma, 4),
            unit="norm",
            status=noise_status,
            threshold_basis="Robust MAD high-pass residual noise floor",
        )
    )

    # Brightness / Exposure
    if bg_median <= thr["bg_brightness_max_good"] and sat_fraction < 0.05:
        exp_status, exp_score = "good", 100.0
    elif bg_median <= thr["bg_brightness_poor"] and sat_fraction < 0.15:
        exp_status, exp_score = "warning", 55.0
        issues.append("bright_sky_background")
        recommendations.append("Move away from streetlamps/light pollution or shorten exposure slightly.")
    else:
        exp_status, exp_score = "poor", 15.0
        issues.append("overexposed_sky")
        recommendations.append("Sky background is too bright or saturated; try a darker location or shorter shutter.")
    subscores.append(exp_score)
    metrics.append(
        QualityMetricDetail(
            name="Sky Background Brightness",
            value=round(bg_median * 100.0, 1),
            unit="%",
            status=exp_status,
            threshold_basis="Dark sky background threshold preserving star dynamic range",
        )
    )

    # Contrast
    if contrast >= thr["contrast_min_good"]:
        con_status, con_score = "good", 100.0
    elif contrast >= thr["contrast_min_poor"]:
        con_status, con_score = "warning", 55.0
        issues.append("low_contrast")
        recommendations.append("Apply astronomical contrast stretch enhancement before detection.")
    else:
        con_status, con_score = "poor", 15.0
        issues.append("very_low_contrast")
        recommendations.append("Very low star-to-sky contrast; lens may be obstructed or sky overcast.")
    subscores.append(con_score)
    metrics.append(
        QualityMetricDetail(
            name="Star-to-Sky Contrast",
            value=round(contrast * 100.0, 1),
            unit="%",
            status=con_status,
            threshold_basis="Noise-adjusted P99.98 minus sky median prominence",
        )
    )

    # Star Visibility
    effective_star_peaks = 0 if is_not_night_sky else star_peaks
    if effective_star_peaks >= thr["min_star_peaks_good"]:
        vis_status, vis_score = "good", 100.0
    elif effective_star_peaks >= 3:
        vis_status, vis_score = "warning", 55.0
        issues.append("few_stars_visible")
        recommendations.append("Try a longer exposure (4-10s) on a tripod to reveal more constellation stars.")
    else:
        vis_status, vis_score = "poor", 15.0
        issues.append("insufficient_stars")
        recommendations.append("Too few stars detected (< 3); check sky clarity and camera obstruction.")
    subscores.append(vis_score)
    metrics.append(
        QualityMetricDetail(
            name="Visible Star Peaks",
            value=float(effective_star_peaks),
            unit="stars",
            status=vis_status,
            threshold_basis="Minimum 6 point-sources needed for robust asterism triangle matching",
        )
    )

    # Motion Blur
    if anisotropy <= thr["motion_anisotropy_max"]:
        mot_status, mot_score = "good", 100.0
    elif anisotropy <= 3.2:
        mot_status, mot_score = "warning", 58.0
        issues.append("slight_motion_trail")
        recommendations.append("Hold device steadier or use a 2-second shutter timer.")
    else:
        mot_status, mot_score = "poor", 20.0
        issues.append("motion_blur_trails")
        recommendations.append("Noticeable star trailing detected; use a tripod or shorter exposure.")
    subscores.append(mot_score)
    metrics.append(
        QualityMetricDetail(
            name="Motion Stability (Anisotropy)",
            value=anisotropy,
            unit="ratio",
            status=mot_status,
            threshold_basis="Second-moment PSF axis ratio across brightest sources",
        )
    )

    weights = [0.10, 0.20, 0.15, 0.15, 0.12, 0.18, 0.10]
    overall = round(float(sum(s * w for s, w in zip(subscores, weights))), 1)

    if is_not_night_sky:
        issues.insert(0, "not_night_sky")
        recommendations.insert(
            0,
            "This does not appear to be a night-sky photograph (uniformly bright background / insufficient dark sky). "
            "Upload an authentic night-sky photograph taken in darkness.",
        )
        overall = min(overall, 28.0)
        verdict = "unsuitable"
    elif overall >= 72.0 and star_peaks >= 4:
        verdict = "suitable"
    elif overall >= 45.0 and star_peaks >= 3:
        verdict = "marginal"
    else:
        verdict = "unsuitable"

    if not recommendations:
        recommendations.append("Image quality is well-suited for star detection and constellation plate solving.")

    return ImageQualityReport(
        quality_score=overall,
        verdict=verdict,
        resolution_width=orig_w,
        resolution_height=orig_h,
        metrics=metrics,
        issues=issues,
        recommendations=recommendations,
        calibration_reference="Empirical reference_skies dataset (PSF FWHM, MAD noise, star prominence)",
    )
