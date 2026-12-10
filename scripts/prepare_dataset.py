"""Prepare labelled synthetic & reference test sky datasets for CV quality & plate-solver calibration."""

import json
import math
import sys
from pathlib import Path
from typing import Dict, List

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.config import settings
from backend.utils.coordinate_utils import gnomonic_project


def render_constellation_sky_image(
    constellation_dict: dict,
    width: int = 960,
    height: int = 720,
    fov_deg: float = 42.0,
    rotation_deg: float = 0.0,
    blur_sigma: float = 0.0,
    noise_sigma: float = 4.0,
    background_level: float = 12.0,
    seed: int = 42,
) -> np.ndarray:
    """Render a physically realistic night-sky test image for a constellation with known J2000 truth."""
    rng = np.random.default_rng(seed)
    img = np.full((height, width, 3), background_level, dtype=np.float32)

    # Subtle sky gradient
    yy, xx = np.mgrid[0:height, 0:width]
    img += (4.0 * (yy / height))[..., None]

    # Background field stars (fainter)
    for _ in range(90):
        fx = float(rng.uniform(15, width - 15))
        fy = float(rng.uniform(15, height - 15))
        amp = float(rng.uniform(30, 95))
        sig = float(rng.uniform(1.0, 1.8))
        x0, x1 = max(0, int(fx - 6)), min(width, int(fx + 7))
        y0, y1 = max(0, int(fy - 6)), min(height, int(fy + 7))
        gx, gy = np.meshgrid(np.arange(x0, x1), np.arange(y0, y1))
        psf = amp * np.exp(-((gx - fx) ** 2 + (gy - fy) ** 2) / (2 * sig**2))
        img[y0:y1, x0:x1] += psf[..., None]

    # Project true constellation stars
    ra0 = float(constellation_dict["center_ra_deg"])
    dec0 = float(constellation_dict["center_dec_deg"])
    focal_px = (width / 2.0) / math.tan(math.radians(fov_deg / 2.0))
    theta = math.radians(rotation_deg)
    cos_t, sin_t = math.cos(theta), math.sin(theta)

    for star in constellation_dict["key_stars"]:
        proj = gnomonic_project(star["ra_deg"], star["dec_deg"], ra0, dec0)
        if proj is None:
            continue
        xi, eta = proj
        # Standard astronomical East-left projection rotated by theta
        dx = -xi * focal_px
        dy = -eta * focal_px
        px = width / 2.0 + dx * cos_t - dy * sin_t
        py = height / 2.0 + dx * sin_t + dy * cos_t
        if not (10 <= px < width - 10 and 10 <= py < height - 10):
            continue
        mag = float(star["mag"])
        amp = max(95.0, min(255.0, 235.0 - mag * 28.0))
        sig = max(1.4, 2.5 - mag * 0.22)
        x0, x1 = max(0, int(px - 10)), min(width, int(px + 11))
        y0, y1 = max(0, int(py - 10)), min(height, int(py + 11))
        gx, gy = np.meshgrid(np.arange(x0, x1), np.arange(y0, y1))
        psf = amp * np.exp(-((gx - px) ** 2 + (gy - py) ** 2) / (2 * sig**2))
        # Realistic slight blue/amber colour tint
        tint = np.array([1.0, 0.96, 0.92]) if mag > 1.0 else np.array([1.05, 0.98, 0.90])
        img[y0:y1, x0:x1] += psf[..., None] * tint

    if blur_sigma > 0.1:
        k = max(3, int(round(blur_sigma * 4)) | 1)
        img = cv2.GaussianBlur(img, (k, k), blur_sigma)

    if noise_sigma > 0:
        img += rng.normal(0.0, noise_sigma, size=img.shape).astype(np.float32)

    return np.clip(img, 0, 255).astype(np.uint8)


def main():
    ref_dir = settings.STORAGE_ROOT / "reference_skies"
    ref_dir.mkdir(parents=True, exist_ok=True)
    const_path = Path(__file__).resolve().parent.parent / "backend" / "data" / "constellations.json"
    data = json.loads(const_path.read_text(encoding="utf-8"))

    manifest: List[Dict] = []
    for c in data["constellations"][:5]:
        code = c["iau_code"]
        good_img = render_constellation_sky_image(c, fov_deg=44.0, rotation_deg=12.0, noise_sigma=3.5)
        good_path = ref_dir / f"{code}_good.png"
        cv2.imwrite(str(good_path), good_img)
        manifest.append({"file": str(good_path), "iau_code": code, "label": "good"})

        blur_img = render_constellation_sky_image(
            c, fov_deg=44.0, blur_sigma=3.8, noise_sigma=14.0, background_level=55.0
        )
        blur_path = ref_dir / f"{code}_degraded.png"
        cv2.imwrite(str(blur_path), blur_img)
        manifest.append({"file": str(blur_path), "iau_code": code, "label": "degraded"})

    (ref_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Generated {len(manifest)} reference sky test images in {ref_dir}")


if __name__ == "__main__":
    main()
