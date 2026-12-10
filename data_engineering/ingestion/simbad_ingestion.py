"""CDS SIMBAD ingestion connector via SIMBAD TAP (CfA mirror) for stellar names & spectral types."""

from typing import Any, Dict, Optional
import pandas as pd

from data_engineering.ingestion.ingestion_config import CATALOGUE_CONFIGS
from data_engineering.ingestion.tap_client import TapClient
from data_engineering.storage.raw_storage import find_latest_bronze_file, save_bronze_dataset


def build_simbad_adql(mag_limit: float, top_n: int = 1500) -> str:
    """Query SIMBAD bright stars joined with visual flux and spectral type."""
    return (
        f"SELECT TOP {int(top_n)} "
        "b.oid, b.main_id, b.ra, b.dec, b.plx_value, b.plx_err, b.pmra, b.pmdec, "
        "b.sp_type, f.V AS vmag "
        "FROM basic AS b "
        "JOIN allfluxes AS f ON b.oid = f.oidref "
        f"WHERE f.V IS NOT NULL AND f.V <= {mag_limit:.3f} "
        "AND b.ra IS NOT NULL AND b.dec IS NOT NULL "
        "AND b.otype = '*' "
        "ORDER BY vmag ASC"
    )


def ingest_simbad(
    mag_limit: Optional[float] = None,
    force: bool = False,
) -> Dict[str, Any]:
    """Ingest bright reference stars from SIMBAD TAP into Bronze storage."""
    cfg = CATALOGUE_CONFIGS["simbad"]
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
        min_interval_seconds=1.5,
        timeout_seconds=30.0,
    )

    adql = build_simbad_adql(target_mag, top_n=cfg.batch_size)
    df = client.query_adql_csv(adql)
    if not df.empty:
        df["source_catalogue"] = "simbad"
        df["data_release"] = "SIMBAD-TAP"

    metadata = save_bronze_dataset(
        df=df,
        catalogue_code=cfg.catalogue_code,
        dataset_version=cfg.dataset_version,
        source_url=cfg.tap_url,
        query_summary=f"SIMBAD bright-star ADQL query (V <= {target_mag})",
        extra_metadata={"skipped_redundant": False},
    )
    return metadata
