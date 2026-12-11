"""Public, read-only catalogue and pipeline provenance summary."""

import json
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.database import get_warehouse_db
from backend.database_models.catalogue_model import DimCatalogue
from backend.database_models.pipeline_model import FactDataQuality, FactPipelineRun, IngestionCheckpoint
from backend.database_models.star_model import DimStar, FactStarMeasurement, StarCrossMatch

router = APIRouter(prefix="/api/provenance", tags=["Data Provenance"])
_CATALOGUE_CONFIG = Path(__file__).resolve().parents[1] / "data" / "catalogue_config.json"


def _iso(value):
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def _catalogue_config() -> dict:
    try:
        data = json.loads(_CATALOGUE_CONFIG.read_text(encoding="utf-8"))
        result = data.get("catalogues", {})
        return result if isinstance(result, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


@router.get("")
def public_provenance(db: Session = Depends(get_warehouse_db)):
    """Return source attribution and aggregate freshness without internal run details."""
    configs = _catalogue_config()
    catalogue_rows = db.query(DimCatalogue).all()
    db_catalogues = {row.catalogue_code: row for row in catalogue_rows}
    checkpoints = {
        row.catalogue_code: row
        for row in db.query(IngestionCheckpoint).all()
    }

    measurement_counts = dict(
        db.query(DimCatalogue.catalogue_code, func.count(FactStarMeasurement.measurement_id))
        .outerjoin(FactStarMeasurement, FactStarMeasurement.catalogue_id == DimCatalogue.catalogue_id)
        .group_by(DimCatalogue.catalogue_code)
        .all()
    )
    star_counts = dict(
        db.query(DimStar.primary_catalogue, func.count(DimStar.star_id))
        .group_by(DimStar.primary_catalogue)
        .all()
    )

    catalogues = []
    for code, info in configs.items():
        db_row = db_catalogues.get(code)
        checkpoint = checkpoints.get(code)
        catalogues.append({
            "code": str(code)[:32],
            "name": str(info.get("full_name") or info.get("name") or code)[:128],
            "release": str(info.get("data_release") or (db_row.data_release if db_row else "Not recorded"))[:64],
            "reference_epoch": info.get("reference_epoch"),
            "attribution": str(info.get("attribution") or (db_row.attribution if db_row else "") or "")[:500],
            "license": str(info.get("license") or (db_row.license_info if db_row else "") or "")[:128],
            "measurement_records": int(measurement_counts.get(code, 0) or 0),
            "integrated_stars": int(star_counts.get(code, 0) or 0),
            "last_ingested_at": _iso(checkpoint.last_ingested_at) if checkpoint else None,
            "dataset_version": str(checkpoint.last_dataset_version)[:64] if checkpoint else None,
        })

    latest_run = db.query(FactPipelineRun).order_by(FactPipelineRun.started_at.desc()).first()
    latest_quality = db.query(FactDataQuality).order_by(FactDataQuality.checked_at.desc()).first()
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "catalogues": catalogues,
        "integrated_star_count": int(db.query(func.count(DimStar.star_id)).scalar() or 0),
        "cross_match_count": int(db.query(func.count(StarCrossMatch.cross_match_id)).scalar() or 0),
        "latest_pipeline": ({
            "name": str(latest_run.pipeline_name)[:128],
            "layer": str(latest_run.layer)[:16],
            "status": latest_run.status if latest_run.status in {"success", "partial", "failed", "running"} else "unknown",
            "started_at": _iso(latest_run.started_at),
            "finished_at": _iso(latest_run.finished_at),
            "records_transformed": max(0, int(latest_run.records_transformed or 0)),
        } if latest_run else None),
        "latest_quality_check": ({
            "catalogue": str(latest_quality.catalogue_code)[:32],
            "layer": str(latest_quality.layer)[:16],
            "checked_at": _iso(latest_quality.checked_at),
            "passed": bool(latest_quality.passed),
            "total_records": max(0, int(latest_quality.total_records or 0)),
            "rejected_records": max(0, int(latest_quality.rejected_records or 0)),
            "duplicate_records": max(0, int(latest_quality.duplicate_records or 0)),
        } if latest_quality else None),
    }
