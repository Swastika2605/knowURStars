"""Privacy checks for explicitly shared observation reports."""

import io
from urllib.parse import urlsplit, parse_qs

import cv2
import numpy as np
from PIL import Image
from fastapi.testclient import TestClient

from backend.config import settings
from backend.database import app_session, init_databases
from backend.database_models.observation_model import UserObservation
from backend.main import app
from backend.services.constellation_identification import load_constellations_reference
from scripts.prepare_dataset import render_constellation_sky_image

init_databases()


def test_share_redacts_private_fields_and_revocation_closes_both_endpoints():
    owner = TestClient(app)
    other_browser = TestClient(app)
    constellation = next(c for c in load_constellations_reference() if c["iau_code"] == "Ori")
    image = render_constellation_sky_image(constellation, width=640, height=480, fov_deg=44.0)
    ok, buffer = cv2.imencode(".png", image)
    assert ok

    uploaded = owner.post(
        "/api/images/upload",
        files={"file": ("private-orion.png", io.BytesIO(buffer.tobytes()), "image/png")},
    )
    assert uploaded.status_code == 200, uploaded.text
    observation_id = uploaded.json()["observation_id"]

    private_note = "journal-private-value-unique-739102"
    saved = owner.put(
        f"/api/history/{observation_id}/journal",
        json={
            "notes": private_note,
            "location_label": "Secret Ridge",
            "latitude_deg": 27.1,
            "longitude_deg": 88.2,
            "equipment": "private camera details",
        },
    )
    assert saved.status_code == 200
    assert other_browser.get(f"/api/history/{observation_id}/share").status_code == 403

    created = owner.post(f"/api/history/{observation_id}/share", json={"expires_in_days": 7})
    assert created.status_code == 201, created.text
    share_path = urlsplit(created.json()["share_path"])
    token = parse_qs(share_path.query).get("token", [""])[0]
    assert len(token) == 43

    public = other_browser.get(f"/api/share/{token}")
    assert public.status_code == 200, public.text
    serialized = public.text
    for private_value in (private_note, "Secret Ridge", "private camera details", "private-orion.png"):
        assert private_value not in serialized
    assert not {"notes", "journal", "latitude_deg", "longitude_deg", "location_label", "equipment"}.intersection(public.json())
    assert "image_endpoint" in public.json()

    shared_image = other_browser.get(f"/api/share/{token}/image")
    assert shared_image.status_code == 200
    assert shared_image.headers["content-type"].startswith("image/jpeg")
    assert cv2.imdecode(np.frombuffer(shared_image.content, dtype=np.uint8), cv2.IMREAD_COLOR) is not None
    assert not Image.open(io.BytesIO(shared_image.content)).getexif()

    page = other_browser.get("/pages/share.html")
    assert page.status_code == 200
    assert page.headers.get("referrer-policy") == "no-referrer"
    assert page.headers.get("x-frame-options") == "DENY"

    revoked = owner.delete(f"/api/history/{observation_id}/share")
    assert revoked.status_code == 200
    assert other_browser.get(f"/api/share/{token}").status_code == 404
    assert other_browser.get(f"/api/share/{token}/image").status_code == 404

    with app_session() as db:
        observation = db.get(UserObservation, observation_id)
        if observation:
            (settings.UPLOADS_DIR / observation.image_path.rsplit("/", 1)[-1]).unlink(missing_ok=True)
            db.delete(observation)


def test_provenance_endpoint_omits_internal_pipeline_fields():
    response = TestClient(app).get("/api/provenance")
    assert response.status_code == 200
    payload = response.json()
    assert len(payload["catalogues"]) == 3
    forbidden_keys = {"endpoint_url", "tap_url", "error_message", "metadata_json", "report_path", "bronze_file_path", "checksum_sha256"}

    def keys_in(value):
        if isinstance(value, dict):
            for key, child in value.items():
                yield key
                yield from keys_in(child)
        elif isinstance(value, list):
            for child in value:
                yield from keys_in(child)

    assert forbidden_keys.isdisjoint(set(keys_in(payload)))
    assert response.headers.get("cache-control", "").startswith("no-store")
    assert "geolocation=(self)" in TestClient(app).get("/pages/tonight.html").headers.get("permissions-policy", "")
