"""Astronomical warehouse data access and bright-star spatial cache."""

import threading
import time
from typing import Any, Dict, List, Optional
from sqlalchemy import or_
from sqlalchemy.orm import Session

from backend.database import warehouse_session
from backend.database_models.star_model import DimStar, StarCrossMatch

_CATALOGUE_CACHE: List[Dict[str, Any]] | None = None
_CACHE_LOADED_AT: float = 0.0
_CACHE_TTL_SEC: float = 300.0
_CACHE_LOCK = threading.RLock()


def invalidate_catalogue_cache() -> None:
    global _CATALOGUE_CACHE, _CACHE_LOADED_AT
    with _CACHE_LOCK:
        _CATALOGUE_CACHE = None
        _CACHE_LOADED_AT = 0.0


def get_reference_catalogue_cache() -> List[Dict[str, Any]]:
    """Return thread-safe TTL-cached catalogued stars for fast in-memory plate-solver matching."""
    global _CATALOGUE_CACHE, _CACHE_LOADED_AT
    now = time.monotonic()
    with _CACHE_LOCK:
        if _CATALOGUE_CACHE is not None and (now - _CACHE_LOADED_AT) < _CACHE_TTL_SEC:
            return _CATALOGUE_CACHE
        with warehouse_session() as db:
            rows = (
                db.query(DimStar)
                .filter(
                    or_(DimStar.apparent_mag <= 6.8, DimStar.is_bright_reference.is_(True))
                )
                .all()
            )
            _CATALOGUE_CACHE = [
                {
                    "star_id": r.star_id,
                    "canonical_name": r.canonical_name,
                    "hip_id": r.hip_id,
                    "gaia_source_id": r.gaia_source_id,
                    "simbad_main_id": r.simbad_main_id,
                    "ra_deg": r.ra_deg,
                    "dec_deg": r.dec_deg,
                    "apparent_mag": r.apparent_mag,
                    "constellation_iau": r.constellation_iau,
                }
                for r in rows
            ]
            _CACHE_LOADED_AT = now
        return _CATALOGUE_CACHE


def query_stars(
    db: Session,
    search: Optional[str] = None,
    catalogue: Optional[str] = None,
    spectral_class: Optional[str] = None,
    constellation_iau: Optional[str] = None,
    max_mag: Optional[float] = None,
    page: int = 1,
    page_size: int = 24,
) -> Dict[str, Any]:
    q = db.query(DimStar)
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(
            or_(
                DimStar.canonical_name.ilike(term),
                DimStar.primary_source_id.ilike(term),
                DimStar.gaia_source_id.ilike(term),
                DimStar.simbad_main_id.ilike(term),
            )
        )
    if catalogue:
        q = q.filter(DimStar.primary_catalogue == catalogue)
    if spectral_class:
        q = q.filter(DimStar.spectral_class == spectral_class.upper())
    if constellation_iau:
        q = q.filter(DimStar.constellation_iau == constellation_iau)
    if max_mag is not None:
        q = q.filter(DimStar.apparent_mag <= max_mag)

    total = q.count()
    items = (
        q.order_by(DimStar.apparent_mag.asc().nullslast(), DimStar.star_id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": items,
    }


def get_star_detail(db: Session, star_id: int) -> Optional[Dict[str, Any]]:
    star = db.get(DimStar, star_id)
    if star is None:
        return None
    cross = db.query(StarCrossMatch).filter(StarCrossMatch.star_id == star_id).all()
    return {
        "star": star,
        "cross_matches": [
            {
                "catalogue_a": c.catalogue_a,
                "identifier_a": c.identifier_a,
                "catalogue_b": c.catalogue_b,
                "identifier_b": c.identifier_b,
                "angular_separation_arcsec": c.angular_separation_arcsec,
                "magnitude_diff": c.magnitude_diff,
                "proper_motion_corrected": c.proper_motion_corrected,
                "match_quality_grade": c.match_quality_grade,
                "match_score": c.match_score,
            }
            for c in cross
        ],
    }
