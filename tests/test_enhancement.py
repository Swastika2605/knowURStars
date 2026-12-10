"""Tests for astronomy-safe image enhancement and centroid preservation."""

from pathlib import Path
import cv2

from backend.services.constellation_identification import load_constellations_reference
from backend.services.image_enhancement import enhance_night_sky_image
from scripts.prepare_dataset import render_constellation_sky_image


def test_enhancement_preserves_original_and_reports_drift(tmp_path: Path):
    orion = next(c for c in load_constellations_reference() if c["iau_code"] == "Ori")
    img = render_constellation_sky_image(orion, width=800, height=600, fov_deg=45.0, noise_sigma=8.0, background_level=38.0)
    orig_path = tmp_path / "orion_raw.png"
    cv2.imwrite(str(orig_path), img)
    orig_bytes = orig_path.read_bytes()

    res = enhance_night_sky_image(
        observation_id=999,
        original_path=orig_path,
        original_url="/uploads/orion_raw.png",
        denoise=True,
        clahe_contrast=True,
        deconvolve_sharpen=True,
        background_flatten=True,
        use_neural_restoration=True,
    )

    assert orig_path.read_bytes() == orig_bytes
    assert "pytorch_psf_deconvolution" in res.operations_applied
    assert len(res.operations_applied) >= 4
    assert res.centroid_drift_px < 2.5
    assert "Original photograph preserved" in res.scientific_disclaimer


def test_pytorch_psf_deconvolution_actively_sharpens_star_peak():
    import numpy as np
    from backend.models.image_restoration import apply_neural_luminance_restoration

    img = np.zeros((64, 64), dtype=np.float32) + 0.04
    img[32, 32] = 0.95
    blurred = cv2.GaussianBlur(img, (7, 7), 1.4)
    restored = apply_neural_luminance_restoration(blurred, iterations=5)
    assert restored.shape == blurred.shape
    assert float(restored[32, 32]) > float(blurred[32, 32])
    assert float(np.abs(restored - blurred).max()) > 0.01
