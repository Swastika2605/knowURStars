"""Tests for OpenCV star detection and PSF false-detection filtering."""

import numpy as np

from backend.services.star_detection import detect_star_candidates
from backend.services.star_filtering import filter_star_candidates


def test_star_detection_subpixel_centroid_and_hot_pixel_rejection():
    h, w = 400, 500
    img = np.full((h, w, 3), 12.0, dtype=np.float32)

    true_stars = [(100.4, 120.7, 200.0, 2.0), (250.8, 190.2, 180.0, 1.8), (370.1, 310.6, 165.0, 1.7)]
    yy, xx = np.mgrid[0:h, 0:w]
    for sx, sy, amp, sig in true_stars:
        psf = amp * np.exp(-((xx - sx) ** 2 + (yy - sy) ** 2) / (2 * sig**2))
        img += psf[..., None]

    # Inject a 1-pixel hot pixel spike
    img[60, 60] = 250.0

    img_u8 = np.clip(img, 0, 255).astype(np.uint8)
    candidates, _ = detect_star_candidates(img_u8, snr_threshold=4.0)
    filtered, rejected = filter_star_candidates(candidates)

    assert rejected >= 1  # hot pixel rejected
    assert len(filtered) == len(true_stars)

    for tx, ty, _, _ in true_stars:
        assert any(abs(s.x - tx) < 0.8 and abs(s.y - ty) < 0.8 for s in filtered)
