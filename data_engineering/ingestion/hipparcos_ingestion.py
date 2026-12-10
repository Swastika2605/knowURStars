"""Hipparcos Main Catalogue (ESA I/239) ingestion connector via ESA Gaia TAP (public.hipparcos)."""

from typing import Any, Dict, List, Optional
import pandas as pd

from data_engineering.ingestion.ingestion_config import CATALOGUE_CONFIGS
from data_engineering.ingestion.tap_client import TapClient
from data_engineering.storage.raw_storage import find_latest_bronze_file, save_bronze_dataset


def build_hipparcos_adql(hip_min: int, hip_max: int, mag_limit: float, top_n: int = 3000) -> str:
    """Build ADQL query against public.hipparcos (ESA TAP mirror of I/239/hip_main)."""
    return (
        f"SELECT TOP {int(top_n)} "
        'hip AS "HIP", ra AS "RAICRS", de AS "DEICRS", vmag AS "Vmag", '
        'plx AS "Plx", e_plx AS "e_Plx", pmra AS "pmRA", pmde AS "pmDE", '
        'b_v AS "B-V", sptype AS "SpType" '
        "FROM public.hipparcos "
        f"WHERE hip >= {int(hip_min)} AND hip < {int(hip_max)} "
        f"AND vmag <= {mag_limit:.3f} "
        "AND ra IS NOT NULL AND de IS NOT NULL "
        "ORDER BY hip ASC"
    )


def ingest_hipparcos(
    mag_limit: Optional[float] = None,
    force: bool = False,
    batch_span: int = 40000,
) -> Dict[str, Any]:
    """Ingest Hipparcos bright stars across full sky in HIP ID batches."""
    cfg = CATALOGUE_CONFIGS["hipparcos"]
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
        min_interval_seconds=1.0,
        timeout_seconds=30.0,
    )

    frames: List[pd.DataFrame] = []
    queries_executed: List[str] = []
    for start_hip in range(1, 120001, batch_span):
        end_hip = start_hip + batch_span
        adql = build_hipparcos_adql(start_hip, end_hip, target_mag, top_n=3000)
        queries_executed.append(adql)
        chunk = client.query_adql_csv(adql)
        if not chunk.empty:
            frames.append(chunk)

    combined = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    if not combined.empty:
        combined["source_catalogue"] = "hipparcos"
        combined["data_release"] = "I/239"

    metadata = save_bronze_dataset(
        df=combined,
        catalogue_code=cfg.catalogue_code,
        dataset_version=cfg.dataset_version,
        source_url=cfg.tap_url,
        query_summary=f"{len(queries_executed)} HIP-batched ADQL queries (Vmag <= {target_mag})",
        extra_metadata={"skipped_redundant": False},
    )
    return metadata
