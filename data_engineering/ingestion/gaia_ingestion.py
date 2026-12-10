"""ESA Gaia DR3 ingestion connector via TAP/ADQL."""

from typing import Any, Dict, List, Optional
import pandas as pd

from data_engineering.ingestion.ingestion_config import CATALOGUE_CONFIGS
from data_engineering.ingestion.tap_client import TapClient
from data_engineering.storage.raw_storage import find_latest_bronze_file, save_bronze_dataset


def build_gaia_adql(mag_min: float, mag_max: float, top_n: int = 2000) -> str:
    """Build ADQL query for Gaia DR3 bright sources in a magnitude bin."""
    return (
        f"SELECT TOP {int(top_n)} "
        "source_id, ra, dec, parallax, parallax_error, pmra, pmdec, "
        "phot_g_mean_mag, bp_rp, teff_gspphot "
        "FROM gaiadr3.gaia_source "
        f"WHERE phot_g_mean_mag >= {mag_min:.3f} AND phot_g_mean_mag < {mag_max:.3f} "
        "AND ra IS NOT NULL AND dec IS NOT NULL "
        "ORDER BY phot_g_mean_mag ASC, source_id ASC"
    )


def ingest_gaia_dr3(
    mag_limit: Optional[float] = None,
    force: bool = False,
    max_per_bin: int = 1500,
) -> Dict[str, Any]:
    """Ingest Gaia DR3 bright-star slices into the Bronze layer.

    Uses magnitude-binned batch queries to stay well within ESA Gaia TAP limits
    and skips redundant downloads when the same dataset version already exists
    unless force=True.
    """
    cfg = CATALOGUE_CONFIGS["gaia_dr3"]
    target_mag = mag_limit if mag_limit is not None else cfg.default_mag_limit
    existing = find_latest_bronze_file(cfg.catalogue_code, cfg.dataset_version)
    if existing is not None and not force:
        df_existing = pd.read_csv(existing)
        return {
            "catalogue_code": cfg.catalogue_code,
            "dataset_version": cfg.dataset_version,
            "skipped_redundant": True,
            "raw_file": str(existing),
            "record_count": int(len(df_existing)),
        }

    client = TapClient(
        tap_url=cfg.tap_url,
        max_retries=cfg.max_retries,
        backoff_seconds=cfg.backoff_seconds,
        min_interval_seconds=cfg.min_interval_seconds,
    )

    # Magnitude bins ensure broad sky coverage across bright stars without hitting row caps
    bins = [(-2.0, 4.0), (4.0, 5.5), (5.5, target_mag)]
    frames: List[pd.DataFrame] = []
    queries_executed: List[str] = []

    for lo, hi in bins:
        if lo >= target_mag:
            continue
        hi_capped = min(hi, target_mag)
        adql = build_gaia_adql(lo, hi_capped, top_n=max_per_bin)
        queries_executed.append(adql)
        chunk = client.query_adql_csv(adql)
        if not chunk.empty:
            frames.append(chunk)

    combined = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    if not combined.empty:
        combined["source_catalogue"] = "gaia_dr3"
        combined["data_release"] = "DR3"

    metadata = save_bronze_dataset(
        df=combined,
        catalogue_code=cfg.catalogue_code,
        dataset_version=cfg.dataset_version,
        source_url=cfg.tap_url,
        query_summary=f"{len(queries_executed)} magnitude-binned ADQL queries (G < {target_mag})",
        extra_metadata={"skipped_redundant": False, "queries": queries_executed},
    )
    return metadata
