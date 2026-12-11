"""Live camera frame sampling and WebSocket astronomical processing pipeline.

Does NOT persist live camera video or frames to disk unless explicitly saved by the user.
"""

import time
from typing import Any, Dict, Optional

import numpy as np

from backend.database import warehouse_session
from backend.database_models.catalogue_model import DimObservationDate
from backend.database_models.pipeline_model import FactIdentificationResult
from backend.services.astronomical_data import get_reference_catalogue_cache
from backend.services.camera_quality import analyze_live_frame_quality
from backend.services.constellation_identification import identify_constellation
from backend.services.star_detection import detect_star_candidates
from backend.services.star_filtering import filter_star_candidates
from backend.utils.image_utils import decode_image_bytes_bgr, resize_for_processing


class LiveFrameSessionProcessor:
    """Maintains per-WebSocket-connection state for adaptive frame throttling & motion detection."""

    def __init__(self, min_interval_sec: float = 0.75) -> None:
        self.min_interval_sec = min_interval_sec
        self._last_processed_ts: float = 0.0
        self._prev_gray_small: Optional[np.ndarray] = None

    def process_frame_bytes(self, frame_bytes: bytes, force: bool = False) -> Dict[str, Any]:
        now = time.monotonic()
        if not force and (now - self._last_processed_ts) < self.min_interval_sec:
            return {"skipped": True, "reason": "frame_sampling_throttle"}

        t0 = time.perf_counter()
        self._last_processed_ts = now
        raw_bgr = decode_image_bytes_bgr(frame_bytes)
        frame_bgr, _ = resize_for_processing(raw_bgr, max_dim=960)
        h, w = frame_bgr.shape[:2]

        quality_info, self._prev_gray_small = analyze_live_frame_quality(
            frame_bgr, self._prev_gray_small
        )

        if quality_info["identification_paused"]:
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            return {
                "skipped": False,
                "frame_width": w,
                "frame_height": h,
                "quality": quality_info,
                "identification_paused": True,
                "star_detection_confidence": 0.0,
                "constellation_match_confidence": 0.0,
                "detected_stars": [],
                "primary_match": None,
                "identified": False,
                "status_message": "No stars detected — point camera at a clear, dark night sky.",
                "processing_ms": elapsed_ms,
                "privacy_notice": "Live frame processed in volatile memory only; not stored.",
            }

        candidates, _ = detect_star_candidates(frame_bgr, max_candidates=120)
        filtered, rejected = filter_star_candidates(candidates)
        if len(filtered) < 3:
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            return {
                "skipped": False,
                "frame_width": w,
                "frame_height": h,
                "quality": quality_info,
                "identification_paused": True,
                "star_detection_confidence": 0.0,
                "constellation_match_confidence": 0.0,
                "detected_stars": [],
                "primary_match": None,
                "identified": False,
                "status_message": "No stars detected — fewer than 3 reliable star sources visible.",
                "processing_ms": elapsed_ms,
                "privacy_notice": "Live frame processed in volatile memory only; not stored.",
            }

        cat_cache = get_reference_catalogue_cache()
        ident = identify_constellation(
            observation_id=0,
            detected_stars=filtered,
            rejected_star_count=rejected,
            image_quality_score=quality_info["quality_score"],
            image_width=w,
            image_height=h,
            catalogue_stars=cat_cache,
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)

        # Record anonymized analytical telemetry (without storing any camera image!)
        try:
            with warehouse_session() as db:
                d_row = db.query(DimObservationDate).order_by(DimObservationDate.date_key.desc()).first()
                db.add(
                    FactIdentificationResult(
                        observation_id=None,
                        date_key=d_row.date_key if d_row else None,
                        source_mode="live",
                        identified_constellation_iau=(
                            ident.primary_match.iau_code if ident.identified and ident.primary_match else None
                        ),
                        success=ident.identified,
                        detected_stars_count=len(filtered),
                        matched_stars_count=(
                            ident.primary_match.matched_star_count if ident.identified and ident.primary_match else 0
                        ),
                        image_quality_score=quality_info["quality_score"],
                        image_quality_verdict=quality_info["verdict"],
                        primary_quality_issue=(
                            quality_info["alerts"][0] if quality_info["alerts"] else None
                        ),
                        star_detection_confidence=ident.star_detection_confidence,
                        constellation_match_confidence=ident.constellation_match_confidence,
                        processing_ms=elapsed_ms,
                    )
                )
        except Exception:
            pass

        return {
            "skipped": False,
            "frame_width": w,
            "frame_height": h,
            "quality": quality_info,
            "identification_paused": False,
            "star_detection_confidence": ident.star_detection_confidence,
            "constellation_match_confidence": ident.constellation_match_confidence,
            "detected_stars": [s.model_dump() for s in filtered[:60]],
            "primary_match": ident.primary_match.model_dump() if (ident.identified and ident.primary_match) else None,
            "identified": ident.identified,
            "status_message": None if ident.identified else "No verified constellation pattern matched.",
            "processing_ms": elapsed_ms,
            "privacy_notice": "Live frame processed in volatile memory only; not stored.",
        }
