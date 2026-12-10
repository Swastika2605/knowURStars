"""Live sky explorer WebSocket and single-frame analysis endpoints."""

import base64
import binascii
import json

from fastapi import APIRouter, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect

from backend.config import settings
from backend.services.live_processing import LiveFrameSessionProcessor

router = APIRouter(tags=["Live Sky Explorer"])


@router.websocket("/ws/live-sky")
async def websocket_live_sky(websocket: WebSocket):
    """Stream camera frames via WebSocket and return real-time quality & star/constellation overlays."""
    origin = websocket.headers.get("origin")
    if origin and origin not in settings.allowed_origins_list:
        await websocket.close(code=1008)
        return
    await websocket.accept()
    processor = LiveFrameSessionProcessor(min_interval_sec=0.7)
    max_frame_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    try:
        while True:
            msg = await websocket.receive()
            if msg.get("type") == "websocket.disconnect":
                break

            raw_bytes: bytes | None = None
            force = False
            try:
                if msg.get("bytes"):
                    raw_bytes = msg["bytes"]
                elif msg.get("text"):
                    txt = msg["text"]
                    if txt.startswith("{"):
                        payload = json.loads(txt)
                        b64 = payload.get("frame", "")
                        if "," in b64:
                            b64 = b64.split(",", 1)[1]
                        if b64:
                            raw_bytes = base64.b64decode(b64, validate=True)
                        force = bool(payload.get("force", False))
                    elif "base64," in txt:
                        raw_bytes = base64.b64decode(txt.split(",", 1)[1], validate=True)
            except (json.JSONDecodeError, binascii.Error, ValueError):
                await websocket.send_json({"error": "Malformed live frame payload"})
                continue

            if not raw_bytes:
                await websocket.send_json({"error": "Empty frame payload"})
                continue
            if len(raw_bytes) > max_frame_bytes:
                await websocket.send_json({"error": "Frame exceeds maximum allowed size"})
                continue

            try:
                result = processor.process_frame_bytes(raw_bytes, force=force)
            except ValueError as exc:
                await websocket.send_json({"error": f"Invalid image frame: {exc}"})
                continue

            await websocket.send_json(result)
    except WebSocketDisconnect:
        return


@router.post("/api/live/analyze-frame")
async def analyze_single_live_frame(file: UploadFile = File(...)):
    """HTTP fallback for single-frame live sky analysis without persisting the frame."""
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    chunks = []
    total = 0
    while True:
        chunk = await file.read(65536)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(status_code=413, detail="Live frame exceeds maximum allowed size.")
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data:
        raise HTTPException(status_code=400, detail="Empty frame payload.")
    processor = LiveFrameSessionProcessor(min_interval_sec=0.0)
    try:
        return processor.process_frame_bytes(data, force=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid or corrupted image frame: {exc}") from exc
