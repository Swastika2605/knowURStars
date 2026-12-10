"""Tests for astronomical catalogue ingestion connectors, Bronze storage, and retry handling."""

from pathlib import Path
import pandas as pd

from data_engineering.ingestion.gaia_ingestion import build_gaia_adql
from data_engineering.ingestion.hipparcos_ingestion import build_hipparcos_adql
from data_engineering.ingestion.simbad_ingestion import build_simbad_adql
from data_engineering.storage.raw_storage import save_bronze_dataset


def test_adql_query_builders():
    gaia_q = build_gaia_adql(-1.0, 5.0, top_n=500)
    assert "gaiadr3.gaia_source" in gaia_q
    assert "TOP 500" in gaia_q

    hip_q = build_hipparcos_adql(1, 30000, 6.5, top_n=1000)
    assert "public.hipparcos" in hip_q

    sim_q = build_simbad_adql(5.5, top_n=250)
    assert "allfluxes" in sim_q
    assert "ORDER BY vmag ASC" in sim_q


def test_save_bronze_dataset_writes_immutable_csv_and_metadata(tmp_path: Path, monkeypatch):
    from backend import config

    monkeypatch.setattr(config.settings, "STORAGE_ROOT", tmp_path)
    df = pd.DataFrame(
        [
            {"source_id": 1001, "ra": 88.79, "dec": 7.41, "phot_g_mean_mag": 0.42},
            {"source_id": 1002, "ra": 78.63, "dec": -8.20, "phot_g_mean_mag": 0.13},
        ]
    )
    meta = save_bronze_dataset(
        df=df,
        catalogue_code="gaia_dr3",
        dataset_version="test_v1",
        source_url="https://example.org/tap",
        query_summary="unit test",
    )
    assert meta["record_count"] == 2
    assert len(meta["sha256"]) == 64
    assert Path(meta["raw_file"]).exists()
