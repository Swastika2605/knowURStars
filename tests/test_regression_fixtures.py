"""End-to-end regression suite executing against curated QA fixture images."""

from pathlib import Path
from fastapi.testclient import TestClient

from backend.main import app

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "regression_cases"
client = TestClient(app)


def test_wall_drawing_fixture_never_identifies_stars_or_constellations():
    filename = "01_wall_drawing_orion_false_positive.jpg"
    img_path = FIXTURES_DIR / filename
    assert img_path.exists(), f"Missing fixture: {img_path}"

    r_up = client.post(
        "/api/images/upload",
        files={"file": (filename, img_path.read_bytes(), "image/jpeg")},
    )
    assert r_up.status_code == 200
    up = r_up.json()
    q = up["quality_report"]
    assert q["verdict"] == "unsuitable"
    assert "not_night_sky" in q["issues"]

    obs_id = up["observation_id"]

    r_det = client.post(f"/api/stars/detect/{obs_id}")
    assert r_det.status_code == 200
    assert r_det.json()["filtered_detections"] == 0

    r_id = client.post(f"/api/constellations/identify/{obs_id}")
    assert r_id.status_code == 200
    ident = r_id.json()
    assert ident["identified"] is False
    assert ident["primary_match"] is None
    assert ident["constellation_match_confidence"] == 0.0
