"""Data cleaning rules for raw astronomical catalogue records.

Strictly preserves missing scientific measurements as NaN/None rather than
fabricating values, while rejecting structurally invalid coordinates or IDs.
"""

from typing import Dict, Tuple
import numpy as np
import pandas as pd


def clean_catalogue_dataframe(df: pd.DataFrame, catalogue_code: str) -> Tuple[pd.DataFrame, Dict[str, int]]:
    """Clean raw DataFrame and return (cleaned_df, rejection_stats)."""
    stats: Dict[str, int] = {
        "input_rows": int(len(df)),
        "rejected_missing_id": 0,
        "rejected_invalid_coords": 0,
        "rejected_invalid_mag": 0,
        "cleaned_rows": 0,
    }
    if df.empty:
        return df.copy(), stats

    work = df.copy()

    # Identify source-specific primary identifier, coordinate, and magnitude columns
    if catalogue_code == "gaia_dr3":
        id_col, ra_col, dec_col, mag_col = "source_id", "ra", "dec", "phot_g_mean_mag"
    elif catalogue_code == "hipparcos":
        id_col, ra_col, dec_col, mag_col = "HIP", "RAICRS", "DEICRS", "Vmag"
    elif catalogue_code == "simbad":
        id_col, ra_col, dec_col, mag_col = "main_id", "ra", "dec", "vmag"
    else:
        raise ValueError(f"Unsupported catalogue_code: {catalogue_code}")

    # 1. Missing primary identifier
    id_valid = work[id_col].notna() & (work[id_col].astype(str).str.strip() != "")
    stats["rejected_missing_id"] = int((~id_valid).sum())
    work = work[id_valid].copy()

    # 2. Coordinate validation: numeric, finite, RA in [0, 360], Dec in [-90, 90]
    work[ra_col] = pd.to_numeric(work[ra_col], errors="coerce")
    work[dec_col] = pd.to_numeric(work[dec_col], errors="coerce")
    coord_valid = (
        work[ra_col].notna()
        & work[dec_col].notna()
        & np.isfinite(work[ra_col])
        & np.isfinite(work[dec_col])
        & (work[ra_col] >= 0.0)
        & (work[ra_col] <= 360.0)
        & (work[dec_col] >= -90.0)
        & (work[dec_col] <= 90.0)
    )
    stats["rejected_invalid_coords"] = int((~coord_valid).sum())
    work = work[coord_valid].copy()

    # Normalize RA=360.0 -> 0.0
    work[ra_col] = work[ra_col] % 360.0

    # 3. Magnitude validation: if present, must lie in physically plausible stellar range [-2.0, 25.0]
    if mag_col in work.columns:
        work[mag_col] = pd.to_numeric(work[mag_col], errors="coerce")
        mag_invalid = work[mag_col].notna() & (
            (~np.isfinite(work[mag_col])) | (work[mag_col] < -2.0) | (work[mag_col] > 25.0)
        )
        stats["rejected_invalid_mag"] = int(mag_invalid.sum())
        work = work[~mag_invalid].copy()

    # 4. Coerce numeric astrometric columns without filling nulls
    for col in work.columns:
        if col not in {id_col, "SpType", "sp_type", "source_catalogue", "data_release", "main_id"}:
            work[col] = pd.to_numeric(work[col], errors="coerce")

    stats["cleaned_rows"] = int(len(work))
    return work.reset_index(drop=True), stats
