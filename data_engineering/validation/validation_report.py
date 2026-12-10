"""Persist data quality reports to disk and warehouse FactDataQuality."""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

from backend.config import settings
from backend.database import warehouse_session
from backend.database_models.pipeline_model import FactDataQuality


def save_quality_report(
    run_id: int,
    catalogue_code: str,
    layer: str,
    report: Dict[str, Any],
) -> Path:
    reports_dir = settings.STORAGE_ROOT / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    report_path = reports_dir / f"dq_{catalogue_code}_{layer}_{stamp}.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    with warehouse_session() as db:
        dq = FactDataQuality(
            run_id=run_id,
            catalogue_code=catalogue_code,
            layer=layer,
            total_records=int(report["total_records"]),
            valid_records=int(report["valid_records"]),
            rejected_records=int(report["rejected_records"]),
            duplicate_records=int(report["duplicate_records"]),
            null_parallax_count=int(report.get("null_parallax_count", 0)),
            null_spectral_count=int(report.get("null_spectral_count", 0)),
            invalid_coord_count=int(report.get("invalid_coord_count", 0)),
            invalid_mag_count=int(report.get("invalid_mag_count", 0)),
            passed=bool(report["passed"]),
            report_path=str(report_path),
            checks_detail_json=json.dumps(report.get("checks", [])),
        )
        db.add(dq)

    return report_path
