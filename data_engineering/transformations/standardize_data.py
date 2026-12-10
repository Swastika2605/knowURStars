"""Schema standardization and physical unit normalization across catalogues."""

import math
import re
from typing import Optional
import numpy as np
import pandas as pd


STANDARD_SILVER_COLUMNS = [
    "primary_catalogue",
    "primary_source_id",
    "gaia_source_id",
    "hip_id",
    "simbad_main_id",
    "canonical_name",
    "ra_orig_deg",
    "dec_orig_deg",
    "reference_epoch",
    "parallax_mas",
    "parallax_error_mas",
    "distance_pc",
    "distance_ly",
    "pmra_mas_yr",
    "pmdec_mas_yr",
    "apparent_mag",
    "mag_band",
    "absolute_mag",
    "color_index",
    "spectral_type",
    "spectral_class",
    "teff_k",
    "dataset_version",
]

_SPECTRAL_CLASS_RE = re.compile(r"^\s*([OBAFGKMLTY])", re.IGNORECASE)


def extract_spectral_class(sp_type: object) -> Optional[str]:
    if sp_type is None or (isinstance(sp_type, float) and math.isnan(sp_type)):
        return None
    s = str(sp_type).strip()
    if not s:
        return None
    m = _SPECTRAL_CLASS_RE.match(s)
    return m.group(1).upper() if m else None


def derive_distance_pc(parallax_mas: object, parallax_err_mas: object) -> Optional[float]:
    """Derive distance in parsecs ONLY when parallax > 0 and SNR >= 2.0 (if error known)."""
    if parallax_mas is None or pd.isna(parallax_mas):
        return None
    plx = float(parallax_mas)
    if plx <= 0.0:
        return None
    if parallax_err_mas is not None and not pd.isna(parallax_err_mas):
        err = float(parallax_err_mas)
        if err > 0 and (plx / err) < 2.0:
            return None
    return round(1000.0 / plx, 4)


def derive_absolute_mag(apparent_mag: object, distance_pc: Optional[float]) -> Optional[float]:
    """Compute absolute magnitude M = m - 5*log10(d_pc) + 5 when both inputs are valid."""
    if distance_pc is None or distance_pc <= 0.0:
        return None
    if apparent_mag is None or pd.isna(apparent_mag):
        return None
    m = float(apparent_mag)
    return round(m - 5.0 * math.log10(distance_pc) + 5.0, 4)


def standardize_catalogue(
    df: pd.DataFrame, catalogue_code: str, dataset_version: str
) -> pd.DataFrame:
    """Transform cleaned source-specific DataFrame into the unified Silver schema."""
    if df.empty:
        return pd.DataFrame(columns=STANDARD_SILVER_COLUMNS)

    out = pd.DataFrame(index=df.index)
    out["primary_catalogue"] = catalogue_code
    out["dataset_version"] = dataset_version

    if catalogue_code == "gaia_dr3":
        src_ids = df["source_id"].astype("int64").astype(str)
        out["primary_source_id"] = src_ids
        out["gaia_source_id"] = src_ids
        out["hip_id"] = pd.Series([pd.NA] * len(df), dtype="Int64")
        out["simbad_main_id"] = None
        out["canonical_name"] = "Gaia DR3 " + src_ids
        out["ra_orig_deg"] = df["ra"].astype(float)
        out["dec_orig_deg"] = df["dec"].astype(float)
        out["reference_epoch"] = 2016.0
        out["parallax_mas"] = df.get("parallax")
        out["parallax_error_mas"] = df.get("parallax_error")
        out["pmra_mas_yr"] = df.get("pmra")
        out["pmdec_mas_yr"] = df.get("pmdec")
        out["apparent_mag"] = df.get("phot_g_mean_mag")
        out["mag_band"] = "G"
        out["color_index"] = df.get("bp_rp")
        out["spectral_type"] = None
        out["spectral_class"] = None
        out["teff_k"] = df.get("teff_gspphot")

    elif catalogue_code == "hipparcos":
        hips = pd.to_numeric(df["HIP"], errors="coerce").astype("Int64")
        out["primary_source_id"] = hips.astype(str)
        out["gaia_source_id"] = None
        out["hip_id"] = hips
        out["simbad_main_id"] = None
        out["canonical_name"] = "HIP " + hips.astype(str)
        out["ra_orig_deg"] = df["RAICRS"].astype(float)
        out["dec_orig_deg"] = df["DEICRS"].astype(float)
        out["reference_epoch"] = 1991.25
        out["parallax_mas"] = df.get("Plx")
        out["parallax_error_mas"] = df.get("e_Plx")
        out["pmra_mas_yr"] = df.get("pmRA")
        out["pmdec_mas_yr"] = df.get("pmDE")
        out["apparent_mag"] = df.get("Vmag")
        out["mag_band"] = "V"
        out["color_index"] = df.get("B-V")
        sp_raw = df.get("SpType")
        out["spectral_type"] = sp_raw.where(sp_raw.notna(), None).astype(object) if sp_raw is not None else None
        out["spectral_class"] = out["spectral_type"].apply(extract_spectral_class)
        out["teff_k"] = np.nan

    elif catalogue_code == "simbad":
        main_ids = df["main_id"].astype(str).str.strip()
        out["primary_source_id"] = main_ids
        out["gaia_source_id"] = None
        out["hip_id"] = pd.Series([pd.NA] * len(df), dtype="Int64")
        out["simbad_main_id"] = main_ids
        out["canonical_name"] = main_ids.str.replace(r"^\*\s+", "", regex=True)
        out["ra_orig_deg"] = df["ra"].astype(float)
        out["dec_orig_deg"] = df["dec"].astype(float)
        out["reference_epoch"] = 2000.0
        out["parallax_mas"] = df.get("plx_value")
        out["parallax_error_mas"] = df.get("plx_err")
        out["pmra_mas_yr"] = df.get("pmra")
        out["pmdec_mas_yr"] = df.get("pmdec")
        out["apparent_mag"] = df.get("vmag")
        out["mag_band"] = "V"
        out["color_index"] = np.nan
        sp_raw = df.get("sp_type")
        out["spectral_type"] = sp_raw.where(sp_raw.notna(), None).astype(object) if sp_raw is not None else None
        out["spectral_class"] = out["spectral_type"].apply(extract_spectral_class)
        out["teff_k"] = np.nan
    else:
        raise ValueError(f"Unsupported catalogue_code: {catalogue_code}")

    distances = [
        derive_distance_pc(plx, err)
        for plx, err in zip(out["parallax_mas"], out["parallax_error_mas"])
    ]
    out["distance_pc"] = distances
    out["distance_ly"] = [round(d * 3.26156, 4) if d is not None else None for d in distances]
    out["absolute_mag"] = [
        derive_absolute_mag(m, d) for m, d in zip(out["apparent_mag"], distances)
    ]
    return out
