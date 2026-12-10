"""Tests for automated data quality validation rules."""

import pandas as pd
from data_engineering.validation.data_quality import run_silver_quality_checks


def test_data_quality_passes_valid_silver_dataframe():
    df = pd.DataFrame(
        [
            {
                "primary_catalogue": "hipparcos",
                "primary_source_id": "32349",
                "ra_deg": 101.287,
                "dec_deg": -16.716,
                "apparent_mag": -1.46,
                "parallax_mas": 379.21,
                "spectral_type": "A1V",
            }
        ]
    )
    report = run_silver_quality_checks(df, "hipparcos")
    assert report["passed"] is True
    assert report["invalid_coord_count"] == 0


def test_data_quality_flags_invalid_coords_and_duplicates():
    df = pd.DataFrame(
        [
            {
                "primary_catalogue": "hipparcos",
                "primary_source_id": "100",
                "ra_deg": 399.0,  # invalid
                "dec_deg": 12.0,
                "apparent_mag": 2.0,
                "parallax_mas": None,
                "spectral_type": None,
            },
            {
                "primary_catalogue": "hipparcos",
                "primary_source_id": "100",  # duplicate
                "ra_deg": 20.0,
                "dec_deg": 12.0,
                "apparent_mag": 2.0,
                "parallax_mas": None,
                "spectral_type": None,
            },
        ]
    )
    report = run_silver_quality_checks(df, "hipparcos")
    assert report["passed"] is False
    assert report["invalid_coord_count"] == 1
