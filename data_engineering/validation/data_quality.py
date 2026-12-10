"""Automated data quality check suite for astronomical datasets."""

from typing import Any, Dict, Optional
import numpy as np
import pandas as pd


def run_silver_quality_checks(
    df: pd.DataFrame,
    catalogue_code: str,
    cleaning_stats: Optional[Dict[str, int]] = None,
    dedup_stats: Optional[Dict[str, int]] = None,
    previous_record_count: Optional[int] = None,
) -> Dict[str, Any]:
    """Evaluate actual data quality metrics without fabricating any scores."""
    total_silver = int(len(df))
    input_rows = int(cleaning_stats.get("input_rows", total_silver)) if cleaning_stats else total_silver
    rejected_rows = int(
        (cleaning_stats.get("rejected_missing_id", 0) if cleaning_stats else 0)
        + (cleaning_stats.get("rejected_invalid_coords", 0) if cleaning_stats else 0)
        + (cleaning_stats.get("rejected_invalid_mag", 0) if cleaning_stats else 0)
    )
    duplicate_rows = int(dedup_stats.get("exact_id_duplicates", 0)) if dedup_stats else 0

    if df.empty:
        return {
            "catalogue_code": catalogue_code,
            "total_records": input_rows,
            "valid_records": 0,
            "rejected_records": rejected_rows,
            "duplicate_records": duplicate_rows,
            "null_parallax_count": 0,
            "null_spectral_count": 0,
            "invalid_coord_count": 0,
            "invalid_mag_count": 0,
            "count_drift_pct": None,
            "passed": False,
            "checks": [{"name": "non_empty", "passed": False, "detail": "Dataset has 0 records"}],
        }

    missing_id_count = int(df["primary_source_id"].isna().sum())
    invalid_coord_count = int(
        (
            df["ra_deg"].isna()
            | df["dec_deg"].isna()
            | (df["ra_deg"] < 0.0)
            | (df["ra_deg"] >= 360.0)
            | (df["dec_deg"] < -90.0)
            | (df["dec_deg"] > 90.0)
        ).sum()
    )
    mag_series = pd.to_numeric(df["apparent_mag"], errors="coerce")
    invalid_mag_count = int(
        (mag_series.notna() & ((mag_series < -2.0) | (mag_series > 25.0) | ~np.isfinite(mag_series))).sum()
    )
    remaining_dups = int(df.duplicated(subset=["primary_catalogue", "primary_source_id"]).sum())
    null_parallax_count = int(df["parallax_mas"].isna().sum())
    null_spectral_count = int(df["spectral_type"].isna().sum())

    count_drift_pct: Optional[float] = None
    drift_ok = True
    if previous_record_count and previous_record_count > 0:
        count_drift_pct = round(
            abs(total_silver - previous_record_count) / float(previous_record_count) * 100.0, 2
        )
        drift_ok = count_drift_pct <= 50.0

    checks = [
        {"name": "non_empty", "passed": total_silver > 0, "observed": total_silver},
        {"name": "required_identifiers", "passed": missing_id_count == 0, "failures": missing_id_count},
        {"name": "celestial_coordinate_bounds", "passed": invalid_coord_count == 0, "failures": invalid_coord_count},
        {"name": "magnitude_physical_range", "passed": invalid_mag_count == 0, "failures": invalid_mag_count},
        {"name": "no_remaining_duplicates", "passed": remaining_dups == 0, "failures": remaining_dups},
        {
            "name": "record_count_stability",
            "passed": drift_ok,
            "drift_pct": count_drift_pct,
        },
    ]
    passed = all(c["passed"] for c in checks)

    return {
        "catalogue_code": catalogue_code,
        "total_records": input_rows,
        "valid_records": total_silver,
        "rejected_records": rejected_rows,
        "duplicate_records": duplicate_rows,
        "null_parallax_count": null_parallax_count,
        "null_spectral_count": null_spectral_count,
        "invalid_coord_count": invalid_coord_count,
        "invalid_mag_count": invalid_mag_count,
        "count_drift_pct": count_drift_pct,
        "passed": passed,
        "checks": checks,
    }
