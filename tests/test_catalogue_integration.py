"""Tests for multi-catalogue cross-identification and provenance preservation."""

import pandas as pd

from data_engineering.transformations.integrate_catalogues import integrate_silver_catalogues
from data_engineering.transformations.standardize_data import standardize_catalogue
from data_engineering.transformations.coordinate_transform import propagate_dataframe_to_j2000


def test_integrate_preserves_original_ids_and_grades_cross_matches():
    hip_raw = pd.DataFrame(
        [
            {
                "HIP": 91262,
                "RAICRS": 279.2347,
                "DEICRS": 38.7837,
                "Vmag": 0.03,
                "Plx": 130.23,
                "e_Plx": 0.36,
                "pmRA": 200.94,
                "pmDE": 286.23,
                "B-V": 0.0,
                "SpType": "A0V",
            }
        ]
    )
    gaia_raw = pd.DataFrame(
        [
            {
                "source_id": 2097781523900000000,
                "ra": 279.2347 + (200.94 * 16.0) / (3600000.0 * 0.78),
                "dec": 38.7837 + (286.23 * 16.0) / 3600000.0,
                "parallax": 130.2,
                "parallax_error": 0.1,
                "pmra": 200.94,
                "pmdec": 286.23,
                "phot_g_mean_mag": 0.05,
                "bp_rp": 0.01,
                "teff_gspphot": 9600.0,
            }
        ]
    )
    simbad_raw = pd.DataFrame(
        [
            {
                "main_id": "* alf Lyr",
                "ra": 279.2347,
                "dec": 38.7837,
                "plx_value": 130.23,
                "plx_err": 0.36,
                "pmra": 200.94,
                "pmdec": 286.23,
                "sp_type": "A0Va",
                "vmag": 0.03,
            }
        ]
    )

    hip_s = propagate_dataframe_to_j2000(standardize_catalogue(hip_raw, "hipparcos", "v1"))
    gaia_s = propagate_dataframe_to_j2000(standardize_catalogue(gaia_raw, "gaia_dr3", "v1"))
    sim_s = propagate_dataframe_to_j2000(standardize_catalogue(simbad_raw, "simbad", "v1"))

    gold_df, cross_df, summary = integrate_silver_catalogues(
        {"hipparcos": hip_s, "gaia_dr3": gaia_s, "simbad": sim_s}
    )

    vega = gold_df[gold_df["hip_id"] == 91262].iloc[0]
    assert vega["gaia_source_id"] == "2097781523900000000"
    assert vega["simbad_main_id"] == "* alf Lyr"
    assert summary["cross_matches_created"] >= 2
    assert set(cross_df["match_quality_grade"]).issubset({"A", "B", "C", "ambiguous"})
