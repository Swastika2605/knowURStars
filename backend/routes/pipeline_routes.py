"""Data engineering pipeline monitoring, execution, and Spark benchmark APIs."""

from typing import Optional
from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy.orm import Session

from backend.database import get_warehouse_db
from backend.database_models.user_model import User
from backend.services.analytics_service import get_pipeline_monitoring_status
from backend.services.astronomical_data import invalidate_catalogue_cache
from backend.services.authentication import require_current_user
from data_engineering.pipelines.full_etl import run_full_etl
from data_engineering.pipelines.incremental_etl import run_incremental_etl

router = APIRouter(prefix="/api/pipeline", tags=["Data Pipeline"])


def _execute_etl_task(mode: str, force: bool) -> None:
    if mode == "full":
        run_full_etl(force_download=force)
    else:
        run_incremental_etl(force_download=force)
    invalidate_catalogue_cache()


@router.get("/status")
def pipeline_status(
    catalogue: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    db: Session = Depends(get_warehouse_db),
):
    return get_pipeline_monitoring_status(
        db=db,
        catalogue_filter=catalogue,
        status_filter=status,
    )


@router.post("/run")
def trigger_pipeline_run(
    background_tasks: BackgroundTasks,
    mode: str = Query(default="incremental", pattern="^(incremental|full)$"),
    force_download: bool = Query(default=False),
    _user: User = Depends(require_current_user),
):
    background_tasks.add_task(_execute_etl_task, mode, force_download)
    return {
        "accepted": True,
        "mode": mode,
        "force_download": force_download,
        "message": "ETL pipeline triggered in background; refresh status to monitor progress.",
    }
