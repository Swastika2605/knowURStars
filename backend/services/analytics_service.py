"""SQL-backed analytical query service and data engineering pipeline monitoring service."""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.config import settings
from data_engineering.spark.spark_config import is_pyspark_available


def _dir_size_mb(path: Path) -> float:
    if not path.exists():
        return 0.0
    total = sum(f.stat().st_size for f in path.rglob("*") if f.is_file())
    return round(total / (1024.0 * 1024.0), 3)


def get_analytics_overview(
    db: Session,
    catalogue_filter: Optional[str] = None,
    spectral_filter: Optional[str] = None,
) -> Dict[str, Any]:
    """Execute actual SQL aggregations against the analytical warehouse."""
    star_where = ["1=1"]
    params: Dict[str, Any] = {}
    if catalogue_filter:
        star_where.append("primary_catalogue = :cat")
        params["cat"] = catalogue_filter
    if spectral_filter:
        star_where.append("spectral_class = :spec")
        params["spec"] = spectral_filter.upper()
    where_sql = " AND ".join(star_where)

    total_stars = db.execute(
        text(f"SELECT COUNT(*) FROM dim_star WHERE {where_sql}"), params
    ).scalar() or 0

    total_cross = db.execute(text("SELECT COUNT(*) FROM star_cross_matches")).scalar() or 0

    constellations_covered = (
        db.execute(
            text(
                f"SELECT COUNT(DISTINCT constellation_iau) FROM dim_star WHERE constellation_iau IS NOT NULL AND {where_sql}"
            ),
            params,
        ).scalar()
        or 0
    )

    brightest_rows = db.execute(
        text(
            f"""
            SELECT star_id, canonical_name, primary_source_id, constellation_iau,
                   apparent_mag, distance_ly, spectral_type
            FROM dim_star
            WHERE apparent_mag IS NOT NULL AND {where_sql}
            ORDER BY apparent_mag ASC
            LIMIT 8
            """
        ),
        params,
    ).mappings().all()

    # Q1: Apparent magnitude distribution
    mag_rows = db.execute(
        text(
            f"""
            SELECT
                CASE
                    WHEN apparent_mag < 0 THEN '< 0 (Brilliant)'
                    WHEN apparent_mag < 2 THEN '0 - 2 (Bright)'
                    WHEN apparent_mag < 4 THEN '2 - 4 (Moderate)'
                    WHEN apparent_mag < 6 THEN '4 - 6 (Naked-Eye)'
                    ELSE '6+ (Faint)'
                END AS label,
                COUNT(*) AS value,
                MIN(apparent_mag) AS sort_key
            FROM dim_star
            WHERE apparent_mag IS NOT NULL AND {where_sql}
            GROUP BY label
            ORDER BY sort_key ASC
            """
        ),
        params,
    ).mappings().all()

    # Q2: Stellar distance distribution
    dist_rows = db.execute(
        text(
            f"""
            SELECT
                CASE
                    WHEN distance_pc < 10 THEN '0 - 10 pc'
                    WHEN distance_pc < 50 THEN '10 - 50 pc'
                    WHEN distance_pc < 150 THEN '50 - 150 pc'
                    WHEN distance_pc < 500 THEN '150 - 500 pc'
                    ELSE '500+ pc'
                END AS label,
                COUNT(*) AS value,
                MIN(distance_pc) AS sort_key
            FROM dim_star
            WHERE distance_pc IS NOT NULL AND distance_pc > 0 AND {where_sql}
            GROUP BY label
            ORDER BY sort_key ASC
            """
        ),
        params,
    ).mappings().all()

    # Q3: Spectral classification distribution
    spec_rows = db.execute(
        text(
            f"""
            SELECT COALESCE(spectral_class, 'Unclassified') AS label, COUNT(*) AS value
            FROM dim_star
            WHERE {where_sql}
            GROUP BY COALESCE(spectral_class, 'Unclassified')
            ORDER BY value DESC
            """
        ),
        params,
    ).mappings().all()

    # Q4: Records per catalogue
    cat_rows = db.execute(
        text(
            """
            SELECT c.catalogue_code, c.catalogue_name, c.data_release,
                   COUNT(m.measurement_id) AS record_count
            FROM dim_catalogue c
            LEFT JOIN fact_star_measurements m ON c.catalogue_id = m.catalogue_id
            GROUP BY c.catalogue_code, c.catalogue_name, c.data_release
            ORDER BY record_count DESC
            """
        )
    ).mappings().all()

    # Q5: Duplicate & rejection counts
    dq_rows = db.execute(
        text(
            """
            SELECT catalogue_code,
                   SUM(total_records) AS total_checked,
                   SUM(valid_records) AS valid_records,
                   SUM(rejected_records) AS rejected_records,
                   SUM(duplicate_records) AS duplicate_records
            FROM fact_data_quality
            GROUP BY catalogue_code
            """
        )
    ).mappings().all()

    # Q6 & Q9: Identification attempts & success rate
    ident_stats = db.execute(
        text(
            """
            SELECT COUNT(*) AS total_observations,
                   SUM(CASE WHEN success THEN 1 ELSE 0 END) AS successful_identifications,
                   AVG(image_quality_score) AS avg_quality_score,
                   AVG(constellation_match_confidence) AS avg_match_confidence
            FROM fact_identification_results
            """
        )
    ).mappings().first()

    # Q7: Most frequent image-quality issues
    issue_rows = db.execute(
        text(
            """
            SELECT primary_quality_issue AS issue, COUNT(*) AS count
            FROM fact_identification_results
            WHERE primary_quality_issue IS NOT NULL
            GROUP BY primary_quality_issue
            ORDER BY count DESC
            LIMIT 10
            """
        )
    ).mappings().all()

    # Q8: Most frequent identified constellations
    const_rows = db.execute(
        text(
            """
            SELECT identified_constellation_iau AS iau_code, COUNT(*) AS count
            FROM fact_identification_results
            WHERE identified_constellation_iau IS NOT NULL
            GROUP BY identified_constellation_iau
            ORDER BY count DESC
            LIMIT 10
            """
        )
    ).mappings().all()

    # Q10: Pipeline duration trend
    trend_rows = db.execute(
        text(
            """
            SELECT run_id, pipeline_name, catalogue_code, layer, status,
                   duration_seconds, records_transformed, started_at
            FROM fact_pipeline_runs
            ORDER BY started_at DESC
            LIMIT 25
            """
        )
    ).mappings().all()

    return {
        "summary": {
            "total_catalogued_stars": int(total_stars),
            "total_cross_matches": int(total_cross),
            "constellations_covered": int(constellations_covered),
            "total_observations_analyzed": int(ident_stats["total_observations"] or 0) if ident_stats else 0,
            "successful_identifications": int(ident_stats["successful_identifications"] or 0) if ident_stats else 0,
            "avg_quality_score": round(float(ident_stats["avg_quality_score"]), 1) if ident_stats and ident_stats["avg_quality_score"] is not None else None,
            "avg_match_confidence": round(float(ident_stats["avg_match_confidence"]), 3) if ident_stats and ident_stats["avg_match_confidence"] is not None else None,
        },
        "magnitude_distribution": [{"label": r["label"], "value": int(r["value"])} for r in mag_rows],
        "distance_distribution": [{"label": r["label"], "value": int(r["value"])} for r in dist_rows],
        "spectral_distribution": [{"label": r["label"], "value": int(r["value"])} for r in spec_rows],
        "catalogue_counts": [dict(r) for r in cat_rows],
        "brightest_stars": [dict(r) for r in brightest_rows],
        "data_quality_summary": [dict(r) for r in dq_rows],
        "quality_issues": [dict(r) for r in issue_rows],
        "top_constellations": [dict(r) for r in const_rows],
        "pipeline_duration_trend": [
            {
                **dict(r),
                "started_at": str(r["started_at"]),
            }
            for r in trend_rows
        ],
    }


def get_pipeline_monitoring_status(
    db: Session,
    catalogue_filter: Optional[str] = None,
    status_filter: Optional[str] = None,
) -> Dict[str, Any]:
    """Retrieve live pipeline execution status, checkpoints, quality reports, and storage info."""
    where = ["1=1"]
    params: Dict[str, Any] = {}
    if catalogue_filter:
        where.append("catalogue_code = :cat")
        params["cat"] = catalogue_filter
    if status_filter:
        where.append("status = :status")
        params["status"] = status_filter
    where_sql = " AND ".join(where)

    runs = db.execute(
        text(
            f"""
            SELECT run_id, run_uuid, pipeline_name, dag_id, catalogue_code, layer,
                   dataset_version, status, started_at, finished_at, duration_seconds,
                   records_ingested, records_transformed, records_rejected,
                   duplicates_detected, execution_engine, error_message
            FROM fact_pipeline_runs
            WHERE {where_sql}
            ORDER BY started_at DESC
            LIMIT 50
            """
        ),
        params,
    ).mappings().all()

    dq_reports = db.execute(
        text(
            """
            SELECT quality_id, run_id, catalogue_code, layer, checked_at,
                   total_records, valid_records, rejected_records, duplicate_records,
                   null_parallax_count, null_spectral_count, invalid_coord_count,
                   invalid_mag_count, passed, report_path
            FROM fact_data_quality
            ORDER BY checked_at DESC
            LIMIT 25
            """
        )
    ).mappings().all()

    checkpoints = db.execute(
        text(
            """
            SELECT catalogue_code, last_dataset_version, last_ingested_at,
                   last_record_count, bronze_file_path, checksum_sha256
            FROM ingestion_checkpoints
            ORDER BY catalogue_code ASC
            """
        )
    ).mappings().all()

    total_ingested = sum(int(r["records_ingested"] or 0) for r in runs if r["layer"] == "bronze")
    total_stars = db.execute(text("SELECT COUNT(*) FROM dim_star")).scalar() or 0
    latest_ingestion = (
        str(checkpoints[0]["last_ingested_at"]) if checkpoints else None
    )

    dags_dir = (
        Path(__file__).resolve().parent.parent.parent
        / "data_engineering"
        / "orchestration"
        / "dags"
    )
    dag_files = sorted(p.name for p in dags_dir.glob("*_dag.py")) if dags_dir.exists() else []

    return {
        "kpis": {
            "total_ingested_records": total_ingested,
            "total_curated_stars": int(total_stars),
            "catalogue_sources_count": len(checkpoints),
            "latest_ingestion_time": latest_ingestion,
            "failed_runs_count": sum(1 for r in runs if r["status"] == "failed"),
        },
        "infrastructure": {
            "database_engine": "PostgreSQL" if settings.is_postgres_warehouse else "SQLite (Local Dev Mode)",
            "pyspark_runtime_available": is_pyspark_available(),
            "airflow_dags_defined": dag_files,
            "storage_mb": {
                "bronze_csv": _dir_size_mb(settings.bronze_dir),
                "silver_parquet": _dir_size_mb(settings.silver_dir),
                "gold_parquet": _dir_size_mb(settings.gold_dir),
                "reports": _dir_size_mb(settings.STORAGE_ROOT / "reports"),
            },
        },
        "checkpoints": [
            {
                **dict(c),
                "bronze_file_path": Path(c["bronze_file_path"]).name if c["bronze_file_path"] else None,
                "last_ingested_at": str(c["last_ingested_at"]),
            }
            for c in checkpoints
        ],
        "runs": [
            {
                **dict(r),
                "started_at": str(r["started_at"]),
                "finished_at": str(r["finished_at"]) if r["finished_at"] else None,
            }
            for r in runs
        ],
        "quality_reports": [
            {
                **dict(q),
                "report_path": Path(q["report_path"]).name if q["report_path"] else None,
                "checked_at": str(q["checked_at"]),
            }
            for q in dq_reports
        ],
    }
