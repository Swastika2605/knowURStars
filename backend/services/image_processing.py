"""Image preprocessing utilities for night-sky photographs."""

import math
from typing import Tuple

import cv2
import numpy as np

# Precompute 15x15 local annulus geometry once for point-source validation
_YY_RING, _XX_RING = np.mgrid[-7:8, -7:8]
_RR_RING = np.hypot(_XX_RING, _YY_RING)
_CORE_MASK = _RR_RING <= 1.5
_RING_MASK = (_RR_RING >= 4.5) & (_RR_RING <= 7.0)
_TOP_MASK = _RING_MASK & (_YY_RING <= -2)
_BOT_MASK = _RING_MASK & (_YY_RING >= 2)
_LEFT_MASK = _RING_MASK & (_XX_RING <= -2)
_RIGHT_MASK = _RING_MASK & (_XX_RING >= 2)
_SECTOR_ANGLES = np.arctan2(_YY_RING, _XX_RING)
_SECTOR_MASKS = [
    _RING_MASK
    & (
        ((_SECTOR_ANGLES >= -math.pi + i * (math.pi / 4.0))
         & (_SECTOR_ANGLES < -math.pi + (i + 1) * (math.pi / 4.0)))
    )
    for i in range(8)
]


def compute_structural_edge_mask(gray_float: np.ndarray) -> Tuple[np.ndarray, float]:
    """Identify extended non-star structural contours (walls, roofs, text, foliage) after noise smoothing.

    Returns (dilated_boolean_mask, structural_edge_fraction_of_frame).
    """
    gs = cv2.GaussianBlur(gray_float, (3, 3), 0.9)
    n_s = max(estimate_noise_mad(gs), 0.004)
    gx_s = cv2.Sobel(gs, cv2.CV_32F, 1, 0, ksize=3)
    gy_s = cv2.Sobel(gs, cv2.CV_32F, 0, 1, ksize=3)
    gmag = np.hypot(gx_s, gy_s)
    edges = (gmag > max(0.08, 6.0 * n_s)).astype(np.uint8)
    n_lbl, lbls, stats, _ = cv2.connectedComponentsWithStats(edges, connectivity=8)
    long_mask = np.zeros_like(edges)
    long_px = 0
    for i in range(1, n_lbl):
        if max(int(stats[i, cv2.CC_STAT_WIDTH]), int(stats[i, cv2.CC_STAT_HEIGHT])) > 24:
            long_mask[lbls == i] = 1
            long_px += int(stats[i, cv2.CC_STAT_AREA])
    dilated = cv2.dilate(long_mask, np.ones((7, 7), np.uint8)) > 0
    return dilated, long_px / float(max(1, gray_float.size))


def compute_gradient_fields(gray_float: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Compute Sobel X/Y luminance gradient fields for structure-tensor isotropy checks."""
    gx = cv2.Sobel(gray_float, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray_float, cv2.CV_32F, 0, 1, ksize=3)
    return gx, gy


def is_isolated_point_source(
    gray_float: np.ndarray,
    gx: np.ndarray,
    gy: np.ndarray,
    py: int,
    px: int,
    noise_sigma: float,
    long_edge_mask: np.ndarray | None = None,
) -> bool:
    """Verify candidate peak is an isolated point source rather than a horizon, building edge, or texture bump.

    Evaluates local raw-luminance sky annulus prominence (preventing smoothing-dip artefacts
    adjacent to dark silhouettes), local annulus MAD SNR (suppressing textured walls/masonry),
    four-quadrant step-edge symmetry, compass decay, and Sobel structure-tensor isotropy.
    """
    h, w = gray_float.shape
    if py < 7 or py >= h - 7 or px < 7 or px >= w - 7:
        return False
    if long_edge_mask is not None and bool(long_edge_mask[py, px]):
        return False

    raw_patch = gray_float[py - 7 : py + 8, px - 7 : px + 8]
    core_peak = float(raw_patch[_CORE_MASK].max())
    ring_vals = raw_patch[_RING_MASK]
    ring_med = float(np.median(ring_vals))
    ring_p75 = float(np.percentile(ring_vals, 75))

    prom_p75 = core_peak - ring_p75
    prom_med = core_peak - ring_med
    if prom_p75 < max(0.032, 3.5 * noise_sigma):
        return False

    ring_mad = float(np.median(np.abs(ring_vals - ring_med)))
    local_noise = max(noise_sigma, 1.4826 * ring_mad, 0.004)
    if prom_med / local_noise < 4.2:
        return False

    step_y = abs(float(raw_patch[_TOP_MASK].mean() - raw_patch[_BOT_MASK].mean()))
    step_x = abs(float(raw_patch[_LEFT_MASK].mean() - raw_patch[_RIGHT_MASK].mean()))
    if max(step_x, step_y) > 0.72 * max(prom_med, 1e-5):
        return False

    # Require outer ring decay across at least 6 of 8 radial compass sectors
    drop_limit = ring_med + 0.45 * max(prom_med, 1e-5)
    dark_sectors = sum(
        1 for sm in _SECTOR_MASKS if sm.any() and float(np.median(raw_patch[sm])) <= drop_limit
    )
    if dark_sectors < 6:
        return False

    # Gradient structure tensor in 9x9 window rejects straight architectural ledges/wires
    pgx = gx[py - 4 : py + 5, px - 4 : px + 5]
    pgy = gy[py - 4 : py + 5, px - 4 : px + 5]
    jxx = float((pgx * pgx).sum())
    jyy = float((pgy * pgy).sum())
    jxy = float((pgx * pgy).sum())
    trace = jxx + jyy
    if trace <= 1e-8:
        return False
    coherence = math.hypot(jxx - jyy, 2.0 * jxy) / trace
    return coherence <= 0.62


def estimate_sky_background(gray_float: np.ndarray, kernel_size: int = 51) -> np.ndarray:
    """Estimate smooth 2D sky background without negative noise-floor bias.

    Downsamples and applies median + large-kernel Gaussian smoothing so point-like stars
    and sensor noise do not bias the sky pedestal downward or upward.
    """
    h, w = gray_float.shape
    scale = 0.25 if min(h, w) >= 200 else 1.0
    small_w = max(16, int(round(w * scale)))
    small_h = max(16, int(round(h * scale)))
    small = cv2.resize(gray_float, (small_w, small_h), interpolation=cv2.INTER_AREA)

    k_med = max(5, (int(kernel_size * scale) // 2) | 1)
    small_u8 = np.clip(small * 255.0, 0, 255).astype(np.uint8)
    med = cv2.medianBlur(small_u8, min(k_med, 31)).astype(np.float32) / 255.0
    bg_small = cv2.GaussianBlur(med, (k_med | 1, k_med | 1), 0)
    return cv2.resize(bg_small, (w, h), interpolation=cv2.INTER_LINEAR)


def estimate_noise_mad(gray_float: np.ndarray) -> float:
    """Robustly estimate Gaussian noise sigma using Median Absolute Deviation of high-pass residual."""
    blurred = cv2.GaussianBlur(gray_float, (5, 5), 1.0)
    residual = gray_float - blurred
    med = float(np.median(residual))
    mad = float(np.median(np.abs(residual - med)))
    return float(1.4826 * mad)
