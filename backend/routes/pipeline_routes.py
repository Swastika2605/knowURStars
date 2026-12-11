"""Data engineering pipeline monitoring, execution, and Spark benchmark APIs."""

import logging
import threading
from typing import Optional
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database import get_warehouse_db, warehouse_engine
from backend.database_models.user_model import User
from backend.services.analytics_service import get_pipeline_monitoring_status
from backend.services.astronomical_data import invalidate_catalogue_cache
from backend.services.authentication import require_current_user
from data_engineering.pipelines.full_etl import run_full_etl
from data_engineering.pipelines.incremental_etl import run_incremental_etl

router = APIRouter(prefix="/api/pipeline", tags=["Data Pipeline"])
_PIPELINE_RUN_LOCK = threading.Lock()
_POSTGRES_ADVISORY_LOCK_KEY = 5428338549932853843
_POSTGRES_LOCK_CONNECTION = None
logger = logging.getLogger(__name__)


def _acquire_pipeline_run_lock() -> bool:
    """Serialize API-triggered runs in-process and across PostgreSQL workers."""
    global _POSTGRES_LOCK_CONNECTION
    if not _PIPELINE_RUN_LOCK.acquire(blocking=False):
        return False

    if not settings.is_postgres_warehouse:
        return True

    connection = None
    try:
        connection = warehouse_engine.connect()
        acquired = connection.execute(
            text("SELECT pg_try_advisory_lock(:lock_key)"),
            {"lock_key": _POSTGRES_ADVISORY_LOCK_KEY},
        ).scalar()
        if not acquired:
            try:
                connection.close()
            finally:
                _PIPELINE_RUN_LOCK.release()
            return False
        connection.commit()
        _POSTGRES_LOCK_CONNECTION = connection
        return True
    except Exception:
        if connection is not None:
            connection.close()
        _PIPELINE_RUN_LOCK.release()
        raise


def _release_pipeline_run_lock() -> None:
    global _POSTGRES_LOCK_CONNECTION
    connection = _POSTGRES_LOCK_CONNECTION
    _POSTGRES_LOCK_CONNECTION = None
    try:
        if connection is not None:
            try:
                connection.execute(
                    text("SELECT pg_advisory_unlock(:lock_key)"),
                    {"lock_key": _POSTGRES_ADVISORY_LOCK_KEY},
                )
            finally:
                connection.close()
    finally:
        _PIPELINE_RUN_LOCK.release()


def _execute_etl_task(mode: str, force: bool) -> None:
    try:
        logger.info("Accepted background ETL run: mode=%s force_download=%s", mode, force)
        if mode == "full":
            run_full_etl(force_download=force, initialize_database=False)
        else:
            run_incremental_etl(force_download=force, initialize_database=False)
        invalidate_catalogue_cache()
    except Exception:
        logger.exception("Background ETL run failed")
    finally:
        _release_pipeline_run_lock()


@router.get("/status")
def pipeline_status(
    user: User = Depends(require_current_user),
    catalogue: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    db: Session = Depends(get_warehouse_db),
):
    allowed_usernames = {
        username.strip().casefold()
        for username in settings.PIPELINE_ADMIN_USERNAMES.split(",")
        if username.strip()
    }
    if not allowed_usernames or user.username.casefold() not in allowed_usernames:
        raise HTTPException(status_code=403, detail="Pipeline operator access is required.")
    try:
        if settings.is_postgres_warehouse:
            db.execute(text("SET LOCAL statement_timeout = '5s'"))
        return get_pipeline_monitoring_status(
            db=db,
            catalogue_filter=catalogue,
            status_filter=status,
        )
    except SQLAlchemyError as exc:
        logger.exception("Pipeline status query failed")
        raise HTTPException(
            status_code=503,
            detail="Pipeline status is temporarily unavailable. Check the warehouse connection and retry.",
        ) from exc


@router.post("/run")
def trigger_pipeline_run(
    background_tasks: BackgroundTasks,
    mode: str = Query(default="incremental", pattern="^(incremental|full)$"),
    force_download: bool = Query(default=False),
    user: User = Depends(require_current_user),
):
    allowed_usernames = {
        username.strip().casefold()
        for username in settings.PIPELINE_ADMIN_USERNAMES.split(",")
        if username.strip()
    }
    if not allowed_usernames or user.username.casefold() not in allowed_usernames:
        raise HTTPException(status_code=403, detail="Pipeline operator access is required.")
    if not _acquire_pipeline_run_lock():
        raise HTTPException(status_code=409, detail="An ETL run is already in progress.")

    try:
        background_tasks.add_task(_execute_etl_task, mode, force_download)
    except Exception:
        _release_pipeline_run_lock()
        raise
    return {
        "accepted": True,
        "mode": mode,
        "force_download": force_download,
        "message": "ETL pipeline triggered in background; refresh status to monitor progress.",
    }
