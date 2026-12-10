"""Analytical SQL dashboard endpoints."""

from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.database import get_warehouse_db
from backend.services.analytics_service import get_analytics_overview

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


@router.get("/overview")
def analytics_overview(
    catalogue: Optional[str] = Query(default=None),
    spectral_class: Optional[str] = Query(default=None),
    db: Session = Depends(get_warehouse_db),
):
    return get_analytics_overview(
        db=db,
        catalogue_filter=catalogue,
        spectral_filter=spectral_class,
    )
