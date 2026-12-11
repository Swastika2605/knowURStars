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


def test_empty_twilight_building_horizon_rejects_false_stars_and_insufficient_quality():
    import cv2
    from backend.services.quality_assessment import assess_image_quality

    h, w = 720, 480
    twilight = np.zeros((h, w, 3), dtype=np.float32)
    for y in range(int(h * 0.65)):
        twilight[y, :] = (0.28 - 0.14 * (y / (h * 0.65))) * 255.0
    twilight[int(h * 0.65) :, :] = 14.0
    rng = np.random.default_rng(42)
    twilight[int(h * 0.65) :, :] += rng.normal(0, 4.0, size=(h - int(h * 0.65), w, 3))
    twilight[int(h * 0.65) : int(h * 0.67), 40:440] = 48.0 + rng.normal(
        0, 3.0, size=(int(h * 0.67) - int(h * 0.65), 400, 3)
    )
    twilight[: int(h * 0.65), :] += rng.normal(0, 1.5, size=(int(h * 0.65), w, 3))
    _, buf = cv2.imencode(".jpg", np.clip(twilight, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 75])
    bldg_img = cv2.imdecode(buf, cv2.IMREAD_COLOR)

    candidates, _ = detect_star_candidates(bldg_img)
    filtered, _ = filter_star_candidates(candidates)
    quality = assess_image_quality(bldg_img)

    assert len(filtered) <= 2
    assert quality.verdict == "unsuitable"
    assert "insufficient_stars" in quality.issues


def test_non_sky_text_foliage_and_indoor_scenes_never_match_stars_or_constellations():
    import cv2
    from backend.services.constellation_identification import identify_constellation
    from backend.services.quality_assessment import is_night_sky_image

    rng = np.random.default_rng(123)

    # 1. Dark UI text screenshot
    txt_img = np.full((720, 480, 3), (18, 12, 8), dtype=np.uint8)
    for row in range(8):
        cv2.putText(
            txt_img,
            f"Observation row {row}: SNR 12.4 FWHM 3.1",
            (30, 80 + row * 70),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (230, 230, 230),
            1,
            cv2.LINE_AA,
        )

    # 2. Dim indoor room with shelf + curtain folds + bright LEDs
    room = rng.normal(loc=42.0, scale=6.0, size=(720, 480, 3)).astype(np.float32)
    room[180:200, 30:450] = 85.0
    room[200:500, 340:480] = rng.normal(loc=65.0, scale=15.0, size=(300, 140, 3))
    for lx, ly in [(80, 120), (210, 175), (310, 176), (410, 175), (150, 340), (260, 345)]:
        cv2.circle(room, (lx, ly), 3, (190, 190, 185), -1)
    _, b_room = cv2.imencode(".jpg", np.clip(room, 0, 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 78])
    room_img = cv2.imdecode(b_room, cv2.IMREAD_COLOR)

    # 3. Tree foliage silhouette against twilight sky
    foliage = np.full((720, 480, 3), 55, dtype=np.uint8)
    for _ in range(180):
        cx, cy = int(rng.integers(0, 480)), int(rng.integers(250, 720))
        cv2.ellipse(
            foliage,
            (cx, cy),
            (int(rng.integers(12, 35)), int(rng.integers(8, 22))),
            float(rng.integers(0, 180)),
            0,
            360,
            (12, 16, 10),
            -1,
        )
    _, b_fol = cv2.imencode(".jpg", foliage, [cv2.IMWRITE_JPEG_QUALITY, 78])
    fol_img = cv2.imdecode(b_fol, cv2.IMREAD_COLOR)

    # 4. Dark high-ISO noise frame + 5. Mid-gray wall
    dark_noise = rng.normal(loc=18.0, scale=14.0, size=(720, 480, 3)).clip(0, 255).astype(np.uint8)
    gray_wall = rng.normal(loc=108.0, scale=12.0, size=(720, 960, 3)).clip(0, 255).astype(np.uint8)

    for img in (txt_img, room_img, fol_img, gray_wall):
        is_sky, _, _ = is_night_sky_image(img)
        assert is_sky is False

    for img in (dark_noise, gray_wall):
        cands, _ = detect_star_candidates(img)
        filt, rej = filter_star_candidates(cands)
        assert len(filt) == 0
        res = identify_constellation(1, filt, rej, 25.0, img.shape[1], img.shape[0], [])
        assert res.identified is False
        assert res.primary_match is None
