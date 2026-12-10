"""Point-Spread Function (PSF) verification & PyTorch candidate scorer for star detection."""

import numpy as np
import torch
import torch.nn as nn


class PSFScoreNet(nn.Module):
    """Compact 2D CNN scoring 11x11 star candidate patches vs. hot-pixel/edge artifacts."""

    def __init__(self) -> None:
        super().__init__()
        self.net = nn.Sequential(
            nn.Conv2d(1, 8, kernel_size=3, padding=1),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(2),
            nn.Conv2d(8, 16, kernel_size=3, padding=1),
            nn.ReLU(inplace=True),
            nn.AdaptiveAvgPool2d((1, 1)),
            nn.Flatten(),
            nn.Linear(16, 1),
            nn.Sigmoid(),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)


def evaluate_psf_symmetry(patch: np.ndarray) -> float:
    """Analytical radial-symmetry and Gaussian-decay score for an 11x11 candidate patch.

    True optical star PSFs peak smoothly near the centre and decay radially;
    single-pixel hot pixels or cosmic rays lack smooth radial wings, while linear
    edges/trails exhibit strong directional asymmetry.
    """
    if patch.shape[0] < 5 or patch.shape[1] < 5:
        return 0.0

    p = patch.astype(np.float32)
    p = p - np.percentile(p, 15)
    p = np.maximum(p, 0.0)
    total = float(p.sum())
    if total <= 1e-6:
        return 0.0

    cy, cx = (p.shape[0] - 1) / 2.0, (p.shape[1] - 1) / 2.0
    yy, xx = np.mgrid[0 : p.shape[0], 0 : p.shape[1]]
    dx = xx - cx
    dy = yy - cy

    mxx = float((p * dx * dx).sum() / total)
    myy = float((p * dy * dy).sum() / total)
    mxy = float((p * dx * dy).sum() / total)

    trace = mxx + myy
    det = mxx * myy - mxy * mxy
    disc = max(0.0, (mxx - myy) ** 2 + 4.0 * mxy * mxy) ** 0.5
    lam1 = 0.5 * (trace + disc)
    lam2 = max(1e-6, 0.5 * (trace - disc))
    roundness = min(1.0, (lam2 / lam1) ** 0.5) if lam1 > 1e-6 else 0.0

    # Reject single-pixel spikes (second moment too tiny < 0.25 px^2)
    if trace < 0.30:
        return 0.15

    # Wing-to-core ratio ensures Gaussian-like falloff rather than flat saturated blob
    center_val = float(p[int(round(cy)), int(round(cx))])
    ring_mask = ((dx * dx + dy * dy) >= 1.5) & ((dx * dx + dy * dy) <= 6.5)
    ring_mean = float(p[ring_mask].mean()) if ring_mask.any() else 0.0
    if center_val <= 1e-6:
        return 0.0
    wing_ratio = ring_mean / center_val
    wing_score = 1.0 if 0.05 <= wing_ratio <= 0.78 else 0.45

    return round(float(0.65 * roundness + 0.35 * wing_score), 3)
