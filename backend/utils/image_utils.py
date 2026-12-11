"""OpenCV & Pillow image loading and helper utilities."""

from pathlib import Path
from typing import Tuple
from io import BytesIO
import cv2
import numpy as np
from PIL import Image, UnidentifiedImageError

from backend.config import settings


def get_encoded_image_dimensions(source: bytes | str | Path) -> Tuple[int, int]:
    """Read image dimensions from headers before allocating the decoded pixel buffer."""
    try:
        image_source = BytesIO(source) if isinstance(source, bytes) else source
        with Image.open(image_source) as image:
            width, height = image.size
    except Image.DecompressionBombError as exc:
        raise ValueError(
            f"Image exceeds the maximum decoded pixel count of {settings.MAX_IMAGE_PIXELS:,}."
        ) from exc
    except (OSError, UnidentifiedImageError) as exc:
        raise ValueError("Image is corrupted or has an unsupported format") from exc

    if width <= 0 or height <= 0:
        raise ValueError("Image dimensions must be positive")
    if width * height > settings.MAX_IMAGE_PIXELS:
        raise ValueError(
            f"Image exceeds the maximum decoded pixel count of {settings.MAX_IMAGE_PIXELS:,}."
        )
    return width, height


def load_image_bgr(path: str | Path) -> np.ndarray:
    """Load an image file in BGR uint8 format using OpenCV."""
    get_encoded_image_dimensions(path)
    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError(f"Unable to decode image at {path}")
    return img


def decode_image_bytes_bgr(raw_bytes: bytes) -> np.ndarray:
    """Decode raw image bytes (JPEG/PNG/WebP) into a BGR numpy array."""
    get_encoded_image_dimensions(raw_bytes)
    arr = np.frombuffer(raw_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Failed to decode image bytes")
    return img


def to_grayscale_float(img_bgr: np.ndarray) -> np.ndarray:
    """Convert BGR uint8 image to luminance float32 in [0.0, 1.0]."""
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    return gray.astype(np.float32) / 255.0


def resize_for_processing(img_bgr: np.ndarray, max_dim: int = 1600) -> Tuple[np.ndarray, float]:
    """Downscale overly large images for memory-safe CV processing, returning (resized, scale_factor)."""
    h, w = img_bgr.shape[:2]
    largest = max(h, w)
    if largest <= max_dim:
        return img_bgr, 1.0
    scale = max_dim / float(largest)
    new_w = max(1, int(round(w * scale)))
    new_h = max(1, int(round(h * scale)))
    resized = cv2.resize(img_bgr, (new_w, new_h), interpolation=cv2.INTER_AREA)
    return resized, scale
