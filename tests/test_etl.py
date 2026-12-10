"""Tests for ETL cleaning, standardization, epoch propagation, deduplication, and incremental skips."""

import math
import pandas as pd

from data_engineering.pipelines.incremental_etl import run_incremental_etl
from data_engineering.transformations.clean_data import clean_catalogue_dataframe
from data_engineering.transformations.coordinate_transform import propagate_dataframe_to_j2000
from data_engineering.transformations.deduplicate_data import deduplicate_within_catalogue
from data_engineering.transformations.standardize_data import standardize_catalogue


def test_clean_standardize_and_preserve_missing_values():
    raw = pd.DataFrame(
        [
            {
                "source_id": 111,
                "ra": 101.287,
                "dec": -16.716,
                "parallax": 379.21,
                "parallax_error": 1.58,
                "pmra": -546.01,
                "pmdec": -1223.07,
                "phot_g_mean_mag": -1.46,
                "bp_rp": 0.01,
                "teff_gspphot": 9940.0,
            },
            {
                # Missing parallax must remain None/NaN (never fabricated!)
                "source_id": 222,
                "ra": 279.234,
                "dec": 38.783,
                "parallax": None,
                "parallax_error": None,
                "pmra": 200.9,
                "pmdec": 286.2,
                "phot_g_mean_mag": 0.03,
                "bp_rp": 0.0,
                "teff_gspphot": None,
            },
            {
                # Invalid RA > 360 should be rejected
                "source_id": 333,
                "ra": 420.0,
                "dec": 10.0,
                "parallax": 5.0,
                "parallax_error": 0.1,
                "pmra": 0.0,
                "pmdec": 0.0,
                "phot_g_mean_mag": 3.0,
                "bp_rp": 0.5,
                "teff_gspphot": 5500.0,
            },
            {
                # Duplicate ID
                "source_id": 111,
                "ra": 101.287,
                "dec": -16.716,
                "parallax": 379.21,
                "parallax_error": 1.58,
                "pmra": -546.01,
                "pmdec": -1223.07,
                "phot_g_mean_mag": -1.46,
                "bp_rp": 0.01,
                "teff_gspphot": 9940.0,
            },
        ]
    )

    cleaned, stats = clean_catalogue_dataframe(raw, "gaia_dr3")
    assert stats["rejected_invalid_coords"] == 1
    assert len(cleaned) == 3

    std = standardize_catalogue(cleaned, "gaia_dr3", "test_v1")
    j2000 = propagate_dataframe_to_j2000(std)
    deduped, dstats = deduplicate_within_catalogue(j2000)

    assert dstats["exact_id_duplicates"] == 1
    assert len(deduped) == 2

    row_missing_plx = deduped[deduped["primary_source_id"] == "222"].iloc[0]
    assert pd.isna(row_missing_plx["distance_pc"])
    assert pd.isna(row_missing_plx["absolute_mag"])

    row_sirius = deduped[deduped["primary_source_id"] == "111"].iloc[0]
    assert math.isclose(row_sirius["distance_pc"], 1000.0 / 379.21, rel_tol=1e-3)
    # Epoch propagated from 2016.0 -> 2000.0 with negative pmdec shifts Dec positively
    assert row_sirius["dec_deg"] > -16.716


def test_incremental_etl_skips_unchanged_checkpoints():
    res = run_incremental_etl(force_download=False)
    assert res["mode"] == "incremental"
    assert res["changed_catalogues"] == []
    assert set(res["skipped_unchanged_catalogues"]) == {"hipparcos", "gaia_dr3", "simbad"}
