"""Tests for night-sky image quality assessment."""

import numpy as np

from backend.services.constellation_identification import load_constellations_reference
from backend.services.quality_assessment import assess_image_quality
from scripts.prepare_dataset import render_constellation_sky_image


def test_quality_assessment_distinguishes_good_vs_degraded():
    constellations = load_constellations_reference()
    orion = next(c for c in constellations if c["iau_code"] == "Ori")

    good_img = render_constellation_sky_image(
        orion, width=960, height=720, fov_deg=45.0, blur_sigma=0.0, noise_sigma=3.0, background_level=10.0
    )
    degraded_img = render_constellation_sky_image(
        orion, width=960, height=720, fov_deg=45.0, blur_sigma=4.0, noise_sigma=18.0, background_level=140.0
    )

    good_report = assess_image_quality(good_img)
    bad_report = assess_image_quality(degraded_img)

    assert good_report.quality_score > bad_report.quality_score
    assert good_report.verdict in ("suitable", "marginal")
    assert bad_report.verdict in ("marginal", "unsuitable")
    assert len(bad_report.issues) > 0
    assert len(bad_report.recommendations) > 0


def test_quality_assessment_detects_dark_obstructed_frame():
    dark = np.zeros((480, 640, 3), dtype=np.uint8)
    report = assess_image_quality(dark)
    assert report.verdict == "unsuitable"
    assert "insufficient_stars" in report.issues


def test_quality_assessment_rejects_bright_textured_non_sky_wall():
    rng = np.random.default_rng(7)
    # Bright beige/cream textured wall with noisy surface dots (no night sky)
    wall = rng.normal(loc=195.0, scale=8.0, size=(720, 960, 3)).clip(0, 255).astype(np.uint8)
    for x, y in zip(rng.integers(50, 910, 40), rng.integers(50, 670, 40)):
        wall[y - 2 : y + 3, x - 2 : x + 3] = (40, 35, 30)
    report = assess_image_quality(wall)
    assert report.verdict == "unsuitable"
    assert report.quality_score <= 28.0
    assert "not_night_sky" in report.issues
