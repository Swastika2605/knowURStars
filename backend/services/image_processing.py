"""Image preprocessing utilities for night-sky photographs."""

import cv2
import numpy as np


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
