"""PyTorch tensor-based Richardson-Lucy PSF deconvolution for astronomical luminance frames.

Uses deterministic 2D Gaussian Point Spread Function (PSF) convolution in PyTorch
(no untrained random CNN weights) to tighten stellar profiles while preserving flux
and centroid geometry.
"""

import math
import numpy as np
import torch
import torch.nn.functional as F


def _gaussian_psf_kernel(kernel_size: int = 5, sigma: float = 1.1) -> torch.Tensor:
    ax = torch.arange(kernel_size, dtype=torch.float32) - (kernel_size - 1) / 2.0
    xx, yy = torch.meshgrid(ax, ax, indexing="ij")
    psf = torch.exp(-(xx**2 + yy**2) / (2.0 * sigma**2))
    psf = psf / psf.sum()
    return psf.view(1, 1, kernel_size, kernel_size)


def apply_neural_luminance_restoration(
    luminance_float: np.ndarray,
    iterations: int = 5,
    sigma: float = 1.05,
) -> np.ndarray:
    """Apply Richardson-Lucy PSF deconvolution using PyTorch 2D tensor convolutions."""
    arr = np.clip(luminance_float.astype(np.float32), 1e-4, 1.0)
    obs = torch.from_numpy(arr).unsqueeze(0).unsqueeze(0)
    est = obs.clone()

    psf = _gaussian_psf_kernel(kernel_size=5, sigma=sigma)
    psf_flip = torch.flip(psf, dims=[2, 3])
    pad = psf.shape[-1] // 2
    eps = 1e-5

    with torch.no_grad():
        for _ in range(max(1, min(iterations, 12))):
            conv = F.conv2d(est, psf, padding=pad) + eps
            ratio = obs / conv
            correction = F.conv2d(ratio, psf_flip, padding=pad)
            est = torch.clamp(est * correction, 0.0, 1.0)

        # Blend conservatively with original (70% restored, 30% original) to avoid ringing artefacts
        blended = torch.clamp(0.70 * est + 0.30 * obs, 0.0, 1.0)
    return blended.squeeze(0).squeeze(0).cpu().numpy()
