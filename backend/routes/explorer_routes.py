"""Star and constellation explorer endpoints backed by the astronomical warehouse."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.database import get_warehouse_db
from backend.database_models.catalogue_model import DimConstellation
from backend.schemas.star_schema import CataloguedStarDetail, CataloguedStarSummary
from backend.services.astronomical_data import get_star_detail, query_stars
from backend.services.constellation_identification import load_constellations_reference

router = APIRouter(prefix="/api/explorer", tags=["Astronomical Explorer"])


@router.get("/stars")
def explore_stars(
    search: Optional[str] = Query(default=None),
    catalogue: Optional[str] = Query(default=None),
    spectral_class: Optional[str] = Query(default=None),
    constellation_iau: Optional[str] = Query(default=None),
    max_mag: Optional[float] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=24, ge=1, le=200),
    db: Session = Depends(get_warehouse_db),
):
    res = query_stars(
        db=db,
        search=search,
        catalogue=catalogue,
        spectral_class=spectral_class,
        constellation_iau=constellation_iau,
        max_mag=max_mag,
        page=page,
        page_size=page_size,
    )
    return {
        "total": res["total"],
        "page": res["page"],
        "page_size": res["page_size"],
        "items": [
            CataloguedStarSummary(
                star_id=s.star_id,
                canonical_name=s.canonical_name,
                primary_catalogue=s.primary_catalogue,
                primary_source_id=s.primary_source_id,
                gaia_source_id=s.gaia_source_id,
                hip_id=s.hip_id,
                simbad_main_id=s.simbad_main_id,
                ra_deg=s.ra_deg,
                dec_deg=s.dec_deg,
                apparent_mag=s.apparent_mag,
                distance_pc=s.distance_pc,
                distance_ly=s.distance_ly,
                spectral_type=s.spectral_type,
                spectral_class=s.spectral_class,
                constellation_iau=s.constellation_iau,
            )
            for s in res["items"]
        ],
    }


@router.get("/stars/{star_id}", response_model=CataloguedStarDetail)
def explore_star_detail(star_id: int, db: Session = Depends(get_warehouse_db)):
    detail = get_star_detail(db, star_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Catalogued star not found.")
    s = detail["star"]
    return CataloguedStarDetail(
        star_id=s.star_id,
        canonical_name=s.canonical_name,
        primary_catalogue=s.primary_catalogue,
        primary_source_id=s.primary_source_id,
        gaia_source_id=s.gaia_source_id,
        hip_id=s.hip_id,
        simbad_main_id=s.simbad_main_id,
        ra_deg=s.ra_deg,
        dec_deg=s.dec_deg,
        coord_epoch=s.coord_epoch,
        parallax_mas=s.parallax_mas,
        parallax_error_mas=s.parallax_error_mas,
        distance_pc=s.distance_pc,
        distance_ly=s.distance_ly,
        pmra_mas_yr=s.pmra_mas_yr,
        pmdec_mas_yr=s.pmdec_mas_yr,
        apparent_mag=s.apparent_mag,
        mag_band=s.mag_band,
        absolute_mag=s.absolute_mag,
        color_index=s.color_index,
        spectral_type=s.spectral_type,
        spectral_class=s.spectral_class,
        teff_k=s.teff_k,
        constellation_iau=s.constellation_iau,
        dataset_version=s.dataset_version,
        cross_matches=detail["cross_matches"],
    )


@router.get("/constellations")
def explore_constellations(db: Session = Depends(get_warehouse_db)):
    ref = load_constellations_reference()
    db_rows = {c.iau_code: c for c in db.query(DimConstellation).all()}
    merged = []
    for c in ref:
        item = dict(c)
        db_c = db_rows.get(c["iau_code"])
        if db_c:
            item["constellation_id"] = db_c.constellation_id
        merged.append(item)
    return {"constellations": merged}
