"""Tests for geometric triangle matching, gnomonic plate solving, and constellation identification."""

import pytest

from backend.services.constellation_identification import (
    identify_constellation,
    load_constellations_reference,
)
from backend.services.star_detection import detect_star_candidates
from backend.services.star_filtering import filter_star_candidates
from scripts.prepare_dataset import render_constellation_sky_image


@pytest.mark.parametrize(
    "iau_code,fov_deg,rotation_deg",
    [
        ("Ori", 42.0, 0.0),
        ("Ori", 52.0, 34.0),
        ("UMa", 46.0, 125.0),
        ("Cas", 36.0, -48.0),
        ("Cyg", 44.0, 72.0),
    ],
)
def test_constellation_identification_under_arbitrary_fov_and_rotation(iau_code, fov_deg, rotation_deg):
    constellations = load_constellations_reference()
    target = next(c for c in constellations if c["iau_code"] == iau_code)

    img = render_constellation_sky_image(
        target,
        width=960,
        height=720,
        fov_deg=fov_deg,
        rotation_deg=rotation_deg,
        noise_sigma=2.5,
        seed=17,
    )

    candidates, _ = detect_star_candidates(img)
    filtered, rejected = filter_star_candidates(candidates)

    res = identify_constellation(
        observation_id=1,
        detected_stars=filtered,
        rejected_star_count=rejected,
        image_quality_score=90.0,
        image_width=960,
        image_height=720,
        catalogue_stars=[],
    )

    assert res.identified is True
    assert res.primary_match is not None
    assert res.primary_match.iau_code == iau_code
    assert res.constellation_match_confidence >= 0.5
    assert res.plate_solution is not None
    assert abs(res.plate_solution["fov_width_deg"] - fov_deg) < 4.0
