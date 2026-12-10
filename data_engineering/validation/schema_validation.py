"""Schema validation against catalogue specifications."""

from typing import Dict, List
import pandas as pd

REQUIRED_RAW_COLUMNS: Dict[str, List[str]] = {
    "gaia_dr3": ["source_id", "ra", "dec", "phot_g_mean_mag"],
    "hipparcos": ["HIP", "RAICRS", "DEICRS", "Vmag"],
    "simbad": ["main_id", "ra", "dec", "vmag"],
}

REQUIRED_SILVER_COLUMNS: List[str] = [
    "primary_catalogue",
    "primary_source_id",
    "ra_deg",
    "dec_deg",
    "coord_epoch",
    "dataset_version",
]


def validate_raw_schema(df: pd.DataFrame, catalogue_code: str) -> Dict[str, object]:
    required = REQUIRED_RAW_COLUMNS.get(catalogue_code)
    if required is None:
        return {"valid": False, "missing_columns": [f"Unknown catalogue: {catalogue_code}"]}
    missing = [c for c in required if c not in df.columns]
    return {
        "valid": len(missing) == 0 and len(df) > 0,
        "missing_columns": missing,
        "row_count": int(len(df)),
    }


def validate_silver_schema(df: pd.DataFrame) -> Dict[str, object]:
    missing = [c for c in REQUIRED_SILVER_COLUMNS if c not in df.columns]
    return {
        "valid": len(missing) == 0,
        "missing_columns": missing,
        "row_count": int(len(df)),
    }
