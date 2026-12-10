"""Immutable Bronze-layer raw data storage with provenance metadata and checksums."""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

import pandas as pd

from backend.utils.file_utils import sha256_file
from data_engineering.storage.storage_config import get_bronze_path


def save_bronze_dataset(
    df: pd.DataFrame,
    catalogue_code: str,
    dataset_version: str,
    source_url: str,
    query_summary: str,
    extra_metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Persist unmodified raw DataFrame to Bronze CSV + metadata sidecar JSON.

    Never overwrites an existing versioned raw CSV if checksum matches; writes
    a timestamped snapshot when new data is ingested.
    """
    ts = datetime.now(timezone.utc)
    stamp = ts.strftime("%Y%m%dT%H%M%SZ")
    csv_path = get_bronze_path(catalogue_code, dataset_version, f"{catalogue_code}_{stamp}.csv")
    meta_path = get_bronze_path(catalogue_code, dataset_version, f"{catalogue_code}_{stamp}_metadata.json")

    df.to_csv(csv_path, index=False)
    checksum = sha256_file(csv_path)

    metadata: Dict[str, Any] = {
        "catalogue_code": catalogue_code,
        "dataset_version": dataset_version,
        "ingested_at": ts.isoformat(),
        "source_url": source_url,
        "query_summary": query_summary,
        "record_count": int(len(df)),
        "columns": list(df.columns),
        "raw_file": str(csv_path),
        "sha256": checksum,
        "file_size_bytes": csv_path.stat().st_size,
    }
    if extra_metadata:
        metadata.update(extra_metadata)

    meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata


def find_latest_bronze_file(catalogue_code: str, dataset_version: Optional[str] = None) -> Optional[Path]:
    """Return the latest Bronze CSV file for a given catalogue (and optional version)."""
    from backend.config import settings

    cat_dir = settings.bronze_dir / catalogue_code
    if not cat_dir.exists():
        return None
    if dataset_version:
        ver_dir = cat_dir / dataset_version
        candidates = sorted(ver_dir.glob("*.csv")) if ver_dir.exists() else []
    else:
        candidates = sorted(cat_dir.rglob("*.csv"))
    return candidates[-1] if candidates else None
