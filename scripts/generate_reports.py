"""Generate consolidated analytical and data quality summary reports from the warehouse."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.config import settings
from backend.database import init_databases, warehouse_session
from backend.database_models.pipeline_model import FactDataQuality, FactPipelineRun
from backend.database_models.star_model import DimStar, StarCrossMatch


def main():
    init_databases()
    with warehouse_session() as db:
        star_count = db.query(DimStar).count()
        cross_count = db.query(StarCrossMatch).count()
        runs = db.query(FactPipelineRun).order_by(FactPipelineRun.started_at.desc()).limit(20).all()
        dqs = db.query(FactDataQuality).order_by(FactDataQuality.checked_at.desc()).limit(20).all()

        summary = {
            "total_catalogued_stars": star_count,
            "total_cross_matches": cross_count,
            "recent_runs": [
                {
                    "run_id": r.run_id,
                    "pipeline_name": r.pipeline_name,
                    "catalogue": r.catalogue_code,
                    "status": r.status,
                    "duration_s": r.duration_seconds,
                    "records_transformed": r.records_transformed,
                }
                for r in runs
            ],
            "recent_quality_checks": [
                {
                    "catalogue": q.catalogue_code,
                    "valid_records": q.valid_records,
                    "rejected_records": q.rejected_records,
                    "duplicate_records": q.duplicate_records,
                    "passed": q.passed,
                }
                for q in dqs
            ],
        }
    out = settings.STORAGE_ROOT / "reports" / "warehouse_summary.json"
    out.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
