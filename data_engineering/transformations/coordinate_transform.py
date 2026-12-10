"""Coordinate epoch propagation and spherical coordinate transforms for Silver/Gold data."""

import numpy as np
import pandas as pd

from backend.utils.coordinate_utils import propagate_proper_motion


def propagate_dataframe_to_j2000(df: pd.DataFrame) -> pd.DataFrame:
    """Propagate all coordinates from their catalogue reference_epoch to J2000.0."""
    if df.empty:
        out = df.copy()
        out["ra_deg"] = pd.Series(dtype=float)
        out["dec_deg"] = pd.Series(dtype=float)
        out["coord_epoch"] = pd.Series(dtype=float)
        return out

    out = df.copy()
    ra_j2000 = []
    dec_j2000 = []

    for row in out.itertuples(index=False):
        pmra = None if pd.isna(row.pmra_mas_yr) else float(row.pmra_mas_yr)
        pmdec = None if pd.isna(row.pmdec_mas_yr) else float(row.pmdec_mas_yr)
        ra2000, dec2000 = propagate_proper_motion(
            float(row.ra_orig_deg),
            float(row.dec_orig_deg),
            pmra,
            pmdec,
            float(row.reference_epoch),
            2000.0,
        )
        ra_j2000.append(ra2000)
        dec_j2000.append(dec2000)

    out["ra_deg"] = np.round(ra_j2000, 7)
    out["dec_deg"] = np.round(dec_j2000, 7)
    out["coord_epoch"] = 2000.0
    return out


def celestial_to_unit_vectors(ra_deg: np.ndarray, dec_deg: np.ndarray) -> np.ndarray:
    """Convert arrays of (RA, Dec) in degrees to 3D unit Cartesian vectors (N, 3)."""
    ra_rad = np.radians(ra_deg)
    dec_rad = np.radians(dec_deg)
    cos_dec = np.cos(dec_rad)
    return np.column_stack(
        [
            cos_dec * np.cos(ra_rad),
            cos_dec * np.sin(ra_rad),
            np.sin(dec_rad),
        ]
    )
