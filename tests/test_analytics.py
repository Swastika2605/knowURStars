"""End-to-end API, authentication, analytics SQL, and pipeline endpoint tests."""

import io
import uuid
from datetime import date
import cv2
from fastapi.testclient import TestClient
import pytest

from backend.config import settings
from backend.database import init_databases
from backend import main as backend_main
from backend.main import app
from backend.routes.auth_routes import compute_age_from_birthday
from backend.services.constellation_identification import load_constellations_reference
from scripts.prepare_dataset import render_constellation_sky_image

init_databases()
client = TestClient(app)


def test_production_startup_does_not_run_database_ddl(monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    monkeypatch.setattr(
        backend_main,
        "init_databases",
        lambda: pytest.fail("production startup must not run database DDL"),
    )
    monkeypatch.setattr(
        backend_main,
        "app_session",
        lambda: pytest.fail("production startup must not query observations"),
    )

    with TestClient(app) as production_client:
        response = production_client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["environment"] == "production"


def test_health_and_analytics_and_pipeline_endpoints():
    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"

    r_analytics = client.get("/api/analytics/overview")
    assert r_analytics.status_code == 200
    data = r_analytics.json()
    assert isinstance(data["summary"]["total_catalogued_stars"], int)
    assert data["summary"]["total_catalogued_stars"] >= 0
    assert isinstance(data["magnitude_distribution"], list)

    # Detailed run status is operator-only; the public page gets a safe summary.
    assert client.get("/api/pipeline/status").status_code == 401
    r_provenance = client.get("/api/provenance")
    assert r_provenance.status_code == 200
    pdata = r_provenance.json()
    assert isinstance(pdata["integrated_star_count"], int)
    assert pdata["integrated_star_count"] >= 0
    assert isinstance(pdata["catalogues"], list)
    assert "runs" not in pdata
    assert "error_message" not in r_provenance.text


def test_auth_upload_enhance_identify_and_delete_flow():
    # Register & login
    uname = f"obs_{uuid.uuid4().hex[:8]}"
    r_reg = client.post(
        "/api/auth/register",
        json={
            "username": uname,
            "email": f"{uname}@example.org",
            "password": "StrongPassword123!",
            "full_name": "Test Observer",
            "age": 24,
        },
    )
    assert r_reg.status_code == 201
    token = r_reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Verify profile retrieval & masked password
    r_me = client.get("/api/auth/me", headers=headers)
    assert r_me.status_code == 200
    me_data = r_me.json()
    assert me_data["username"] == uname
    assert me_data["age"] == 24
    assert me_data["masked_password"] == "********"
    assert "StrongPassword123!" not in r_me.text
    assert "hashed_password" not in me_data

    # Verify birthday auto-age boundary (day before vs on birthday)
    assert compute_age_from_birthday(date(2000, 12, 11), today=date(2026, 12, 10)) == 25
    assert compute_age_from_birthday(date(2000, 12, 10), today=date(2026, 12, 10)) == 26

    # Update profile name & birthday -> age updates automatically
    today = date.today()
    bday_today = date(today.year - 25, today.month, today.day)
    r_upd = client.put(
        "/api/auth/me",
        json={"full_name": "Updated Observer", "birthday": bday_today.isoformat(), "avatar_id": "saturn"},
        headers=headers,
    )
    assert r_upd.status_code == 200
    assert r_upd.json()["full_name"] == "Updated Observer"
    assert r_upd.json()["birthday"] == bday_today.isoformat()
    assert r_upd.json()["age"] == 25
    assert r_upd.json()["avatar_id"] == "saturn"
    assert r_upd.json()["masked_password"] == "********"
    assert client.get("/api/auth/me", headers=headers).json()["avatar_id"] == "saturn"
    assert client.put("/api/auth/me", json={"avatar_id": "invalid_avatar"}, headers=headers).status_code == 422
    assert client.get("/pages/profile.html").status_code == 200
    assert client.get("/js/avatars.js").status_code == 200

    # Render Orion image and upload
    orion = next(c for c in load_constellations_reference() if c["iau_code"] == "Ori")
    img = render_constellation_sky_image(orion, width=960, height=720, fov_deg=44.0, rotation_deg=15.0)
    ok, buf = cv2.imencode(".png", img)
    assert ok

    r_up = client.post(
        "/api/images/upload",
        files={"file": ("orion_test.png", io.BytesIO(buf.tobytes()), "image/png")},
        headers=headers,
    )
    assert r_up.status_code == 200
    obs_id = r_up.json()["observation_id"]

    # Enhance
    r_enh = client.post("/api/enhance", json={"observation_id": obs_id}, headers=headers)
    assert r_enh.status_code == 200
    assert r_enh.json()["centroid_drift_px"] < 2.5

    # Identify constellation
    r_id = client.post(f"/api/constellations/identify/{obs_id}", headers=headers)
    assert r_id.status_code == 200
    ident = r_id.json()
    assert ident["identified"] is True
    assert ident["primary_match"]["iau_code"] == "Ori"

    # History contains observation
    r_hist = client.get("/api/history", headers=headers)
    assert r_hist.status_code == 200
    assert any(item["observation_id"] == obs_id for item in r_hist.json()["items"])

    # Delete observation
    r_del = client.delete(f"/api/history/{obs_id}", headers=headers)
    assert r_del.status_code == 200
    assert r_del.json()["deleted"] is True


def test_non_sky_wall_photo_rejected_from_identification():
    import numpy as np

    rng = np.random.default_rng(99)
    wall = rng.normal(loc=190.0, scale=9.0, size=(720, 960, 3)).clip(0, 255).astype(np.uint8)
    for x, y in zip(rng.integers(20, 940, 60), rng.integers(20, 700, 60)):
        wall[y - 1 : y + 2, x - 1 : x + 2] = (245, 240, 235)
    ok, buf = cv2.imencode(".png", wall)
    assert ok

    r_up = client.post(
        "/api/images/upload",
        files={"file": ("wall.png", io.BytesIO(buf.tobytes()), "image/png")},
    )
    assert r_up.status_code == 200
    q = r_up.json()["quality_report"]
    assert q["verdict"] == "unsuitable"
    assert "not_night_sky" in q["issues"]

    obs_id = r_up.json()["observation_id"]
    r_id = client.post(f"/api/constellations/identify/{obs_id}")
    assert r_id.status_code == 200
    ident = r_id.json()
    assert ident["identified"] is False
    assert ident["primary_match"] is None
    assert ident["star_detection_confidence"] == 0.0
    assert ident["constellation_match_confidence"] == 0.0
    assert "Not a night-sky photograph" in (ident["uncertainty_note"] or "")
