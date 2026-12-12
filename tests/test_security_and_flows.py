"""Security (IDOR, JWT, XSS/SQLi, upload validation), WebSocket, performance, and full-page tests."""

import base64
import io
import py_compile
import struct
import time
import uuid
import zlib
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from statistics import median

import cv2
import numpy as np
from fastapi.testclient import TestClient
import jwt

from backend.config import PROJECT_ROOT, settings
from backend.database import app_session, init_databases
from backend.database_models.observation_model import UserObservation
from backend.main import app
from backend.routes import pipeline_routes
from backend.services.authentication import hash_password, verify_password
from backend.services.constellation_identification import load_constellations_reference
from scripts.prepare_dataset import render_constellation_sky_image

init_databases()
client = TestClient(app)


def _register_user(prefix: str = "sec"):
    uname = f"{prefix}_{uuid.uuid4().hex[:8]}"
    res = client.post(
        "/api/auth/register",
        json={
            "username": uname,
            "email": f"{uname}@example.org",
            "password": "ValidPassword123!",
            "full_name": f"Tester {uname}",
            "birthday": "2000-05-15",
        },
    )
    assert res.status_code == 201, res.text
    token = res.json()["access_token"]
    return uname, {"Authorization": f"Bearer {token}"}, res.json()["user"]


def test_idor_protection_across_all_observation_endpoints():
    _, headers_a, _ = _register_user("owner")
    _, headers_b, _ = _register_user("attacker")

    orion = next(c for c in load_constellations_reference() if c["iau_code"] == "Ori")
    img = render_constellation_sky_image(orion, width=800, height=600, fov_deg=44.0)
    ok, buf = cv2.imencode(".png", img)
    assert ok

    up = client.post(
        "/api/images/upload",
        files={"file": ("../../traversal/orion.png", io.BytesIO(buf.tobytes()), "image/png")},
        headers=headers_a,
    )
    assert up.status_code == 200
    obs_id = up.json()["observation_id"]
    signed_url = up.json()["image_url"]
    bare_upload_path = signed_url.split("?", 1)[0]
    # Path traversal stripped to safe basename
    assert up.json()["filename"] == "orion.png"
    assert ".." not in up.json()["image_url"]

    # Both User B and completely unauthenticated callers must get 403 on User A's private observation AND raw upload URL
    anon_client = TestClient(app)
    assert anon_client.get(f"/api/images/{obs_id}").status_code == 403
    assert anon_client.get(bare_upload_path).status_code == 403

    for caller_headers in ({}, headers_b):
        assert client.get(f"/api/images/{obs_id}", headers=caller_headers).status_code == 403
        assert client.get(f"/api/quality/{obs_id}", headers=caller_headers).status_code == 403
        assert client.get(bare_upload_path, headers=caller_headers).status_code == 403
        assert (
            client.post("/api/enhance", json={"observation_id": obs_id}, headers=caller_headers).status_code
            == 403
        )
        assert client.post(f"/api/stars/detect/{obs_id}", headers=caller_headers).status_code == 403
        assert (
            client.post(f"/api/constellations/identify/{obs_id}", headers=caller_headers).status_code
            == 403
        )
        assert client.delete(f"/api/history/{obs_id}", headers=caller_headers).status_code == 403

    # Owner A retains full workflow access (including signed URL and Bearer header) and cleans up
    assert client.get(f"/api/images/{obs_id}", headers=headers_a).status_code == 200
    assert client.get(bare_upload_path, headers=headers_a).status_code == 200
    assert anon_client.get(signed_url).status_code == 200
    assert client.get(f"/api/quality/{obs_id}", headers=headers_a).status_code == 200
    enh = client.post("/api/enhance", json={"observation_id": obs_id}, headers=headers_a)
    assert enh.status_code == 200
    enh_signed_url = enh.json()["enhanced_image_url"]
    enh_bare_path = enh_signed_url.split("?", 1)[0]
    assert anon_client.get(enh_bare_path).status_code == 403
    assert anon_client.get(enh_signed_url).status_code == 200
    assert client.post(f"/api/stars/detect/{obs_id}", headers=headers_a).status_code == 200
    assert (
        client.post(f"/api/constellations/identify/{obs_id}", headers=headers_a).status_code == 200
    )
    assert client.delete(f"/api/history/{obs_id}", headers=headers_a).status_code == 200

    # Pipeline trigger requires authentication; logout blacklists token
    assert anon_client.post("/api/pipeline/run").status_code == 401
    assert client.post("/api/auth/logout", headers=headers_a).status_code == 200
    assert client.get("/api/auth/me", headers=headers_a).status_code == 401


def test_guest_observation_cannot_be_deleted_without_ownership():
    orion = next(c for c in load_constellations_reference() if c["iau_code"] == "Ori")
    img = render_constellation_sky_image(orion, width=720, height=540, fov_deg=44.0)
    ok, buf = cv2.imencode(".png", img)
    assert ok

    upload = client.post(
        "/api/images/upload",
        files={"file": ("guest-orion.png", io.BytesIO(buf.tobytes()), "image/png")},
    )
    assert upload.status_code == 200
    observation_id = upload.json()["observation_id"]

    # Guest listings remain readable, but deletion requires authenticated ownership.
    assert client.delete(f"/api/history/{observation_id}").status_code == 401
    _, other_user_headers, _ = _register_user("guest_attacker")
    assert client.delete(f"/api/history/{observation_id}", headers=other_user_headers).status_code == 403
    assert client.get(f"/api/images/{observation_id}").status_code == 200


def test_guest_observations_are_scoped_to_the_uploading_browser():
    guest_a = TestClient(app)
    guest_b = TestClient(app)
    orion = next(c for c in load_constellations_reference() if c["iau_code"] == "Ori")
    img = render_constellation_sky_image(orion, width=720, height=540, fov_deg=44.0)
    ok, buf = cv2.imencode(".png", img)
    assert ok

    upload = guest_a.post(
        "/api/images/upload",
        files={"file": ("guest-private.png", io.BytesIO(buf.tobytes()), "image/png")},
    )
    assert upload.status_code == 200
    observation_id = upload.json()["observation_id"]
    image_url = upload.json()["image_url"]

    try:
        own_history = guest_a.get("/api/history").json()
        other_history = guest_b.get("/api/history").json()
        assert observation_id in {item["observation_id"] for item in own_history["items"]}
        assert observation_id not in {item["observation_id"] for item in other_history["items"]}
        assert guest_a.get(f"/api/images/{observation_id}").status_code == 200
        assert guest_a.get(image_url).status_code == 200
        assert guest_b.get(f"/api/images/{observation_id}").status_code == 403
        assert guest_b.get(image_url).status_code == 403
    finally:
        with app_session() as db:
            obs = db.get(UserObservation, observation_id)
            if obs:
                (settings.UPLOADS_DIR / Path(obs.image_path).name).unlink(missing_ok=True)
                db.delete(obs)


def test_long_passwords_are_hashed_without_bcrypt_truncation():
    long_password = "ValidPassword123!" + ("é" * 60)
    password_hash = hash_password(long_password)

    assert password_hash.startswith("$bcrypt-sha256$")
    assert verify_password(long_password, password_hash)
    assert not verify_password(long_password + "x", password_hash)


def test_pipeline_trigger_requires_allowlisted_operator_and_serializes_runs(monkeypatch):
    username, headers, _ = _register_user("pipeline_operator")
    pipeline_client = TestClient(app)
    monkeypatch.setattr(settings, "PIPELINE_ADMIN_USERNAMES", "")
    assert pipeline_client.post("/api/pipeline/run", headers=headers).status_code == 403
    assert pipeline_client.get("/api/pipeline/status", headers=headers).status_code == 403

    monkeypatch.setattr(settings, "PIPELINE_ADMIN_USERNAMES", username)
    assert pipeline_client.get("/api/pipeline/status", headers=headers).status_code == 200
    assert pipeline_routes._PIPELINE_RUN_LOCK.acquire(blocking=False)
    try:
        assert pipeline_client.post("/api/pipeline/run", headers=headers).status_code == 409
    finally:
        pipeline_routes._PIPELINE_RUN_LOCK.release()

    monkeypatch.setattr(pipeline_routes, "run_incremental_etl", lambda **_kwargs: {})
    response = pipeline_client.post("/api/pipeline/run", headers=headers)
    assert response.status_code == 200
    assert response.json()["accepted"] is True
    assert not pipeline_routes._PIPELINE_RUN_LOCK.locked()


def test_jwt_tampering_expiry_password_and_sqli_guards():
    uname, headers_a, _ = _register_user("jwt")

    # Tampered signature & expired token rejected
    expired = jwt.encode(
        {
            "sub": "1",
            "username": uname,
            "exp": int((datetime.now(timezone.utc) - timedelta(minutes=5)).timestamp()),
        },
        settings.SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    wrong_key = jwt.encode(
        {
            "sub": "1",
            "username": uname,
            "exp": int((datetime.now(timezone.utc) + timedelta(minutes=30)).timestamp()),
        },
        "wrong-signing-key-with-at-least-32-characters",
        algorithm=settings.JWT_ALGORITHM,
    )
    legacy_default_key_token = jwt.encode(
        {
            "sub": "1",
            "username": uname,
            "tv": 1,
            "exp": int((datetime.now(timezone.utc) + timedelta(minutes=30)).timestamp()),
        },
        "dev-knowurstars-secret-key-override-in-production-env",
        algorithm=settings.JWT_ALGORITHM,
    )
    malformed_claims = jwt.decode(
        headers_a["Authorization"].removeprefix("Bearer "),
        settings.SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
    )
    malformed_claims["tv"] = []
    malformed_claim_token = jwt.encode(
        malformed_claims, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM
    )
    fresh_client = TestClient(app)
    assert fresh_client.get("/api/auth/me").status_code == 401
    assert fresh_client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401
    assert fresh_client.get("/api/auth/me", headers={"Authorization": f"Bearer {wrong_key}"}).status_code == 401
    assert fresh_client.get("/api/auth/me", headers={"Authorization": f"Bearer {legacy_default_key_token}"}).status_code == 401
    assert fresh_client.get("/api/auth/me", headers={"Authorization": f"Bearer {malformed_claim_token}"}).status_code == 401
    assert fresh_client.get("/api/auth/me", headers={"Authorization": "Bearer not.a.jwt"}).status_code == 401
    # Explicit invalid Bearer overrides valid session cookie and is rejected
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer not.a.jwt"}).status_code == 401

    # Password update requires valid current_password
    r_bad_pw = client.put(
        "/api/auth/me",
        json={"current_password": "WrongPassword!", "new_password": "NewStrongPassword99!"},
        headers=headers_a,
    )
    assert r_bad_pw.status_code == 400

    # Future birthday rejected
    future_day = (date.today() + timedelta(days=5)).isoformat()
    assert client.put("/api/auth/me", json={"birthday": future_day}, headers=headers_a).status_code == 422

    # Weak password rejected on registration (missing uppercase / digit / special symbol)
    assert (
        client.post(
            "/api/auth/register",
            json={"username": f"weak_{uuid.uuid4().hex[:8]}", "email": f"weak_{uuid.uuid4().hex[:8]}@example.org", "password": "alllowercasepassword"},
        ).status_code
        == 422
    )

    # SQL injection payload in explorer search and analytics filters safely parameterized
    baseline_total = client.get("/api/explorer/stars").json()["total"]
    sqli = "' OR 1=1; DROP TABLE dim_star; --"
    r_sqli = client.get("/api/explorer/stars", params={"search": sqli})
    assert r_sqli.status_code == 200
    assert r_sqli.json()["total"] == 0
    assert client.get("/api/explorer/stars").json()["total"] == baseline_total


def test_file_upload_security_fuzzing():
    # Empty file
    assert (
        client.post(
            "/api/images/upload",
            files={"file": ("empty.png", io.BytesIO(b""), "image/png")},
        ).status_code
        == 400
    )

    # Disguised HTML/script masquerading as PNG MIME + extension
    assert (
        client.post(
            "/api/images/upload",
            files={"file": ("evil.png", io.BytesIO(b"<html><script>alert(1)</script></html>"), "image/png")},
        ).status_code
        == 400
    )

    # Unsupported extension (.svg)
    assert (
        client.post(
            "/api/images/upload",
            files={"file": ("vector.svg", io.BytesIO(b"<svg/>"), "image/svg+xml")},
        ).status_code
        == 400
    )

    # Valid PNG magic bytes with corrupt body -> cleanly 400
    assert (
        client.post(
            "/api/images/upload",
            files={"file": ("corrupt.png", io.BytesIO(b"\x89PNG\r\n\x1a\nCORRUPTDATA"), "image/png")},
        ).status_code
        == 400
    )

    # A tiny PNG header that advertises a huge decoded raster is rejected before OpenCV allocates it.
    ihdr = struct.pack(">II", 100_000, 100_000) + bytes([8, 2, 0, 0, 0])
    def png_chunk(kind, payload):
        return (
            struct.pack(">I", len(payload))
            + kind
            + payload
            + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)
        )

    oversized_png = (
        b"\x89PNG\r\n\x1a\n"
        + png_chunk(b"IHDR", ihdr)
        + png_chunk(b"IDAT", zlib.compress(b"\x00\x00\x00\x00"))
        + png_chunk(b"IEND", b"")
    )
    upload_response = client.post(
        "/api/images/upload",
        files={"file": ("oversized.png", io.BytesIO(oversized_png), "image/png")},
    )
    assert upload_response.status_code == 413
    live_response = client.post(
        "/api/live/analyze-frame",
        files={"file": ("oversized.png", io.BytesIO(oversized_png), "image/png")},
    )
    assert live_response.status_code == 400


def test_websocket_and_live_frame_resilience_and_latency():
    with client.websocket_connect("/ws/live-sky") as ws:
        # Malformed JSON -> clean error message (socket remains alive)
        ws.send_text("{bad-json")
        assert "error" in ws.receive_json()

        # Malformed base64 -> clean error message
        ws.send_text('{"frame":"data:image/jpeg;base64,!!!notbase64!!!"}')
        assert "error" in ws.receive_json()

        # Corrupted bytes -> clean error message
        ws.send_text('{"frame":"data:image/jpeg;base64,aGVsbG8="}')
        assert "error" in ws.receive_json()

        # Bright non-sky wall frame -> identification_paused = True with dark sky alert
        rng = np.random.default_rng(12)
        wall = rng.normal(200.0, 5.0, (360, 480, 3)).clip(0, 255).astype(np.uint8)
        ok, wbuf = cv2.imencode(".jpg", wall)
        assert ok
        ws.send_text(
            '{"frame":"data:image/jpeg;base64,'
            + base64.b64encode(wbuf.tobytes()).decode("ascii")
            + '","force":true}'
        )
        wall_res = ws.receive_json()
        assert wall_res["identification_paused"] is True
        assert any("night sky" in a.lower() or "bright" in a.lower() for a in wall_res["quality"]["alerts"])

        # Valid Orion frames -> first transition frame pauses for camera movement delta, steady second frame identifies Orion
        orion = next(c for c in load_constellations_reference() if c["iau_code"] == "Ori")
        sky = render_constellation_sky_image(orion, width=720, height=540, fov_deg=44.0)
        ok, sbuf = cv2.imencode(".jpg", sky)
        assert ok
        sky_payload = (
            '{"frame":"data:image/jpeg;base64,'
            + base64.b64encode(sbuf.tobytes()).decode("ascii")
            + '","force":true}'
        )
        ws.send_text(sky_payload)
        transition_res = ws.receive_json()
        assert transition_res["identification_paused"] is True

        ws.send_text(sky_payload)
        sky_res = ws.receive_json()
        assert sky_res["identification_paused"] is False
        assert sky_res["identified"] is True
        assert sky_res["primary_match"]["iau_code"] == "Ori"
        steady_latencies = [sky_res["processing_ms"]]
        for _ in range(2):
            ws.send_text(sky_payload)
            steady_res = ws.receive_json()
            assert steady_res["identification_paused"] is False
            assert steady_res["identified"] is True
            assert steady_res["primary_match"]["iau_code"] == "Ori"
            steady_latencies.append(steady_res["processing_ms"])
        assert median(steady_latencies) < 2500

    # HTTP fallback corrupted bytes -> 400 (not 500)
    r_bad = client.post(
        "/api/live/analyze-frame",
        files={"file": ("bad.jpg", io.BytesIO(b"notanimage"), "image/jpeg")},
    )
    assert r_bad.status_code == 400

    # HTTP fallback empty twilight+building frame -> paused with 0 stars and no constellation match
    twilight = np.zeros((480, 360, 3), dtype=np.float32)
    twilight[:300, :] = 46.0
    twilight[300:, :] = 14.0
    twilight[300:312, 30:330] = 52.0
    ok_t, tbuf = cv2.imencode(".jpg", twilight.astype(np.uint8))
    assert ok_t
    r_empty = client.post(
        "/api/live/analyze-frame",
        files={"file": ("twilight_roof.jpg", io.BytesIO(tbuf.tobytes()), "image/jpeg")},
    )
    assert r_empty.status_code == 200
    empty_data = r_empty.json()
    assert empty_data["identification_paused"] is True
    assert empty_data["detected_stars"] == []
    assert empty_data["identified"] is False
    assert empty_data["primary_match"] is None
    assert "no stars detected" in empty_data["status_message"].lower()

    # /api/stars/detect also blocks non-sky images with 0 stars
    u_resp = client.post(
        "/api/images/upload",
        files={"file": ("wall_frame.jpg", io.BytesIO(wbuf.tobytes()), "image/jpeg")},
    )
    assert u_resp.status_code == 200
    obs_wall_id = u_resp.json()["observation_id"]
    det_resp = client.post(f"/api/stars/detect/{obs_wall_id}")
    assert det_resp.status_code == 200
    det_json = det_resp.json()
    assert det_json["filtered_detections"] == 0
    assert det_json["stars"] == []


def test_all_frontend_pages_security_headers_and_assets():
    pages = [
        "/",
        "/pages/upload.html",
        "/pages/live-sky.html",
        "/pages/results.html",
        "/pages/star-explorer.html",
        "/pages/constellation-explorer.html",
        "/pages/learning.html",
        "/pages/history.html",
        "/pages/profile.html",
        "/pages/login.html",
        "/pages/register.html",
        "/pages/data-insights.html",
        "/pages/demo.html",
        "/pages/tonight.html",
        "/pages/share.html",
        "/pages/data-provenance.html",
    ]
    for p in pages:
        resp = client.get(p)
        assert resp.status_code == 200, f"Failed loading {p}"
        assert resp.headers.get("x-content-type-options") == "nosniff"
        assert resp.headers.get("x-frame-options") == "DENY"
        assert "script-src 'self'" in (resp.headers.get("content-security-policy") or "")
        assert "frame-ancestors 'none'" in (resp.headers.get("content-security-policy") or "")
        assert "no-cache" in (resp.headers.get("cache-control") or "")
        # Ensure removed Data Pipeline Monitor links do not leak into public navigation
        assert "data-pipeline.html" not in resp.text
        # Ensure no leaked on-screen reset code preview element exists
        assert "fp-dev-preview" not in resp.text

    # Confirm all DAG scripts compile cleanly without syntax errors
    dag_dir = PROJECT_ROOT / "data_engineering" / "orchestration" / "dags"
    for py_file in dag_dir.glob("*.py"):
        py_compile.compile(str(py_file), doraise=True)


def test_api_performance_slos():
    timings = {}
    for name, url in (
        ("health", "/api/health"),
        ("constellations", "/api/constellations"),
        ("stars_search", "/api/explorer/stars?search=Rigel&page_size=20"),
        ("analytics", "/api/analytics/overview"),
    ):
        # Warm caches and discard startup variance; use the median of three wall-clock samples.
        warmup = client.get(url)
        assert warmup.status_code == 200
        samples = []
        for _ in range(3):
            t0 = time.perf_counter()
            resp = client.get(url)
            samples.append((time.perf_counter() - t0) * 1000.0)
            assert resp.status_code == 200
        timings[name] = median(samples)

    assert timings["health"] < 250.0
    assert timings["constellations"] < 300.0
    assert timings["stars_search"] < 500.0
    assert timings["analytics"] < 800.0


def test_forgot_and_reset_password_flow(monkeypatch):
    from backend.routes import auth_routes

    uname, old_headers, user_obj = _register_user("fpuser")

    # 1. Fail closed (503) and NEVER expose codes when SMTP is not configured
    monkeypatch.setattr(auth_routes, "is_smtp_configured", lambda: False)
    r_unconf = client.post("/api/auth/forgot-password", json={"username_or_email": user_obj["email"]})
    assert r_unconf.status_code == 503
    assert "reset_code" not in r_unconf.text

    # 2. Configure mocked SMTP email sender and verify code goes ONLY to email (never HTTP response)
    emailed = []

    def fake_send_email(recipient_email: str, username: str, reset_code: str) -> None:
        emailed.append({"email": recipient_email, "username": username, "code": reset_code})

    monkeypatch.setattr(auth_routes, "is_smtp_configured", lambda: True)
    monkeypatch.setattr(auth_routes, "send_password_reset_email", fake_send_email)

    # Nonexistent account sends zero email and returns generic response
    r_miss = client.post("/api/auth/forgot-password", json={"username_or_email": "nonexistent_user_xyz"})
    assert r_miss.status_code == 200
    assert r_miss.json()["accepted"] is True
    assert len(emailed) == 0

    # Valid user sends reset email strictly to registered email; response contains NO secret
    r_req = client.post("/api/auth/forgot-password", json={"username_or_email": user_obj["email"]})
    assert r_req.status_code == 200
    assert "dev_reset_code" not in r_req.json()
    assert len(emailed) == 1
    assert emailed[0]["email"] == user_obj["email"]
    reset_code = emailed[0]["code"]
    assert reset_code not in r_req.text

    # 3. Wrong code brute-force lockout: 5 wrong guesses burn the token
    for _ in range(5):
        r_bad = client.post(
            "/api/auth/reset-password",
            json={
                "username_or_email": uname,
                "reset_code": "BAD0-CODE",
                "new_password": "BrandNewPassword123!",
            },
        )
        assert r_bad.status_code == 400

    # Even the real code now fails because the burned token exceeded 5 attempts
    assert (
        client.post(
            "/api/auth/reset-password",
            json={
                "username_or_email": uname,
                "reset_code": reset_code,
                "new_password": "BrandNewPassword123!",
            },
        ).status_code
        == 400
    )

    # 4. Request a fresh emailed code, reset password, verify old JWT immediately invalidates
    r_req2 = client.post("/api/auth/forgot-password", json={"username_or_email": uname})
    assert r_req2.status_code == 200
    assert len(emailed) == 2
    fresh_code = emailed[1]["code"]
    assert fresh_code not in r_req2.text

    r_ok = client.post(
        "/api/auth/reset-password",
        json={
            "username_or_email": uname,
            "reset_code": fresh_code,
            "new_password": "BrandNewPassword123!",
        },
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["reset"] is True

    # Old JWT token issued before reset must be rejected immediately
    assert client.get("/api/auth/me", headers=old_headers).status_code == 401

    # Single-use: reusing fresh_code fails
    assert (
        client.post(
            "/api/auth/reset-password",
            json={
                "username_or_email": uname,
                "reset_code": fresh_code,
                "new_password": "AnotherPassword456!",
            },
        ).status_code
        == 400
    )

    # Old password fails, new password logs in cleanly with Cache-Control: no-store
    assert (
        client.post(
            "/api/auth/login",
            json={"username_or_email": uname, "password": "ValidPassword123!"},
        ).status_code
        == 401
    )
    r_new_login = client.post(
        "/api/auth/login",
        json={"username_or_email": uname, "password": "BrandNewPassword123!"},
    )
    assert r_new_login.status_code == 200
    assert "no-store" in (r_new_login.headers.get("cache-control") or "")


def test_login_wrong_inputs_return_plain_english_errors():
    # Empty / short login inputs -> clear 422 validation
    r_blank = client.post("/api/auth/login", json={"username_or_email": "   ", "password": ""})
    assert r_blank.status_code == 422

    # Nonexistent account or wrong password -> human-friendly 401
    r_unknown = client.post(
        "/api/auth/login",
        json={"username_or_email": "no_such_observer_999", "password": "SomePassword9!"},
    )
    assert r_unknown.status_code == 401
    detail = r_unknown.json()["detail"]
    assert "incorrect" in detail.lower()
    assert "please check" in detail.lower()
