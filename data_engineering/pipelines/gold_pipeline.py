"""Gold pipeline: cross-catalogue integration, Parquet curation, and idempotent warehouse loading."""

import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

import pandas as pd

from backend.database import init_databases, warehouse_session
from backend.database_models.catalogue_model import (
    DimCatalogue,
    DimConstellation,
    DimDataSource,
    DimObservationDate,
)
from backend.database_models.pipeline_model import FactPipelineRun
from backend.database_models.star_model import DimStar, FactStarMeasurement, StarCrossMatch
from data_engineering.ingestion.ingestion_config import CATALOGUE_CONFIGS
from data_engineering.storage.parquet_storage import read_silver_parquet, write_gold_parquet
from data_engineering.transformations.integrate_catalogues import integrate_silver_catalogues


def _seed_reference_dimensions() -> Dict[str, int]:
    """Idempotently populate dim_catalogue, dim_data_source, dim_constellation, and today's date."""
    data_dir = Path(__file__).resolve().parent.parent.parent / "backend" / "data"
    cat_cfg = json.loads((data_dir / "catalogue_config.json").read_text(encoding="utf-8"))
    const_cfg = json.loads((data_dir / "constellations.json").read_text(encoding="utf-8"))

    catalogue_id_map: Dict[str, int] = {}
    with warehouse_session() as db:
        for code, info in cat_cfg.get("catalogues", {}).items():
            existing = db.query(DimCatalogue).filter(DimCatalogue.catalogue_code == code).first()
            if not existing:
                existing = DimCatalogue(
                    catalogue_code=code,
                    catalogue_name=info["full_name"],
                    data_release=info["data_release"],
                    reference_epoch=info.get("reference_epoch"),
                    attribution=info.get("attribution"),
                    license_info=info.get("license"),
                )
                db.add(existing)
                db.flush()
            catalogue_id_map[code] = existing.catalogue_id

            src = db.query(DimDataSource).filter(DimDataSource.source_code == f"{code}_tap").first()
            if not src:
                db.add(
                    DimDataSource(
                        source_code=f"{code}_tap",
                        endpoint_url=info["tap_url"],
                        protocol="TAP/ADQL",
                        rate_limit_rpm=info.get("rate_limit_rpm"),
                        description=info["full_name"],
                    )
                )

        for c in const_cfg.get("constellations", []):
            existing_c = (
                db.query(DimConstellation)
                .filter(DimConstellation.iau_code == c["iau_code"])
                .first()
            )
            if not existing_c:
                db.add(
                    DimConstellation(
                        iau_code=c["iau_code"],
                        name=c["name"],
                        latin_genitive=c.get("latin_genitive"),
                        english_meaning=c.get("english_meaning"),
                        hemisphere=c.get("hemisphere"),
                        area_sq_deg=c.get("area_sq_deg"),
                        best_month=c.get("best_month"),
                        center_ra_deg=c.get("center_ra_deg"),
                        center_dec_deg=c.get("center_dec_deg"),
                        mythology_summary=c.get("mythology_summary"),
                    )
                )

        now = datetime.now(timezone.utc)
        dkey = int(now.strftime("%Y%m%d"))
        if not db.query(DimObservationDate).filter(DimObservationDate.date_key == dkey).first():
            db.add(
                DimObservationDate(
                    date_key=dkey,
                    full_date=now.strftime("%Y-%m-%d"),
                    year=now.year,
                    month=now.month,
                    day=now.day,
                    quarter=(now.month - 1) // 3 + 1,
                )
            )

    return catalogue_id_map


def _clean_val(v: Any) -> Any:
    if v is None:
        return None
    try:
        if pd.isna(v):
            return None
    except TypeError:
        pass
    return v


def run_gold_pipeline(initialize_database: bool = True) -> Dict[str, Any]:
    """Integrate Silver datasets into Gold Parquet and load warehouse star & cross-match tables."""
    if initialize_database:
        init_databases()
    run_uuid = str(uuid.uuid4())
    started = datetime.now(timezone.utc)
    t0 = time.perf_counter()

    with warehouse_session() as db:
        run = FactPipelineRun(
            run_uuid=run_uuid,
            pipeline_name="gold_catalogue_integration",
            dag_id="catalogue_integration_dag",
            catalogue_code="integrated",
            layer="gold",
            dataset_version="gold_integrated_v1",
            status="running",
            started_at=started,
            execution_engine="pandas_scipy_kdtree",
        )
        db.add(run)
        db.flush()
        run_id = run.run_id

    try:
        catalogue_id_map = _seed_reference_dimensions()

        silver_frames: Dict[str, pd.DataFrame] = {}
        for cat, cfg in CATALOGUE_CONFIGS.items():
            df = read_silver_parquet(cat, cfg.dataset_version)
            if df is not None and not df.empty:
                silver_frames[cat] = df

        missing_catalogues = sorted(set(CATALOGUE_CONFIGS) - set(silver_frames))
        if missing_catalogues:
            raise ValueError(
                "Gold rebuild stopped; required Silver snapshots are missing or empty for: "
                + ", ".join(missing_catalogues)
            )

        gold_df, cross_df, summary = integrate_silver_catalogues(silver_frames)
        gold_path = write_gold_parquet(gold_df, "stars_integrated", "gold_integrated_v1")
        cross_path = (
            write_gold_parquet(cross_df, "star_cross_matches", "gold_integrated_v1")
            if not cross_df.empty
            else None
        )

        # Idempotent warehouse upsert for dim_star, fact_star_measurements, and star_cross_matches
        with warehouse_session() as db:
            existing_stars = {
                (s.primary_catalogue, s.primary_source_id): s
                for s in db.query(DimStar).all()
            }

            star_key_to_id: Dict[tuple, int] = {}
            source_key_to_id: Dict[tuple, int] = {}
            for row in gold_df.to_dict(orient="records"):
                key = (str(row["primary_catalogue"]), str(row["primary_source_id"]))
                obj = existing_stars.get(key)
                if obj is None:
                    obj = DimStar(
                        primary_catalogue=key[0],
                        primary_source_id=key[1],
                        canonical_name=_clean_val(row.get("canonical_name")),
                        gaia_source_id=_clean_val(row.get("gaia_source_id")),
                        hip_id=(
                            int(row["hip_id"])
                            if _clean_val(row.get("hip_id")) is not None
                            else None
                        ),
                        simbad_main_id=_clean_val(row.get("simbad_main_id")),
                        ra_deg=float(row["ra_deg"]),
                        dec_deg=float(row["dec_deg"]),
                        coord_epoch=float(row.get("coord_epoch", 2000.0)),
                        parallax_mas=_clean_val(row.get("parallax_mas")),
                        parallax_error_mas=_clean_val(row.get("parallax_error_mas")),
                        distance_pc=_clean_val(row.get("distance_pc")),
                        distance_ly=_clean_val(row.get("distance_ly")),
                        pmra_mas_yr=_clean_val(row.get("pmra_mas_yr")),
                        pmdec_mas_yr=_clean_val(row.get("pmdec_mas_yr")),
                        apparent_mag=_clean_val(row.get("apparent_mag")),
                        mag_band=_clean_val(row.get("mag_band")),
                        absolute_mag=_clean_val(row.get("absolute_mag")),
                        color_index=_clean_val(row.get("color_index")),
                        spectral_type=_clean_val(row.get("spectral_type")),
                        spectral_class=_clean_val(row.get("spectral_class")),
                        teff_k=_clean_val(row.get("teff_k")),
                        constellation_iau=_clean_val(row.get("constellation_iau")),
                        is_bright_reference=bool(row.get("is_bright_reference", False)),
                        dataset_version=str(row.get("dataset_version", "gold_integrated_v1")),
                    )
                    db.add(obj)
                    db.flush()
                    existing_stars[key] = obj
                else:
                    # Treat the current complete Gold snapshot as authoritative.
                    obj.canonical_name = _clean_val(row.get("canonical_name"))
                    obj.gaia_source_id = _clean_val(row.get("gaia_source_id"))
                    obj.hip_id = int(row["hip_id"]) if _clean_val(row.get("hip_id")) is not None else None
                    obj.simbad_main_id = _clean_val(row.get("simbad_main_id"))
                    obj.ra_deg = float(row["ra_deg"])
                    obj.dec_deg = float(row["dec_deg"])
                    obj.coord_epoch = float(row.get("coord_epoch", 2000.0))
                    obj.parallax_mas = _clean_val(row.get("parallax_mas"))
                    obj.parallax_error_mas = _clean_val(row.get("parallax_error_mas"))
                    obj.distance_pc = _clean_val(row.get("distance_pc"))
                    obj.distance_ly = _clean_val(row.get("distance_ly"))
                    obj.pmra_mas_yr = _clean_val(row.get("pmra_mas_yr"))
                    obj.pmdec_mas_yr = _clean_val(row.get("pmdec_mas_yr"))
                    obj.apparent_mag = _clean_val(row.get("apparent_mag"))
                    obj.mag_band = _clean_val(row.get("mag_band"))
                    obj.absolute_mag = _clean_val(row.get("absolute_mag"))
                    obj.color_index = _clean_val(row.get("color_index"))
                    obj.spectral_type = _clean_val(row.get("spectral_type"))
                    obj.spectral_class = _clean_val(row.get("spectral_class"))
                    obj.teff_k = _clean_val(row.get("teff_k"))
                    obj.constellation_iau = _clean_val(row.get("constellation_iau"))
                    obj.is_bright_reference = bool(row.get("is_bright_reference", False))
                    obj.dataset_version = str(row.get("dataset_version", "gold_integrated_v1"))
                    obj.updated_at = datetime.now(timezone.utc)
                star_key_to_id[key] = obj.star_id
                source_key_to_id[key] = obj.star_id
                # A Gold row can represent several upstream identifiers. Keep each
                # original source key mapped to the canonical star so every source
                # measurement is retained in the warehouse fact table.
                for source_catalogue, source_identifier in (
                    ("gaia_dr3", row.get("gaia_source_id")),
                    ("hipparcos", row.get("hip_id")),
                    ("simbad", row.get("simbad_main_id")),
                ):
                    if _clean_val(source_identifier) is not None:
                        source_key_to_id[(source_catalogue, str(source_identifier))] = obj.star_id

            # Cross-match rows are the authoritative bridge for secondary
            # catalogue IDs; include them even if a nullable Gold dimension field
            # was absent from a particular integrated row.
            for match in cross_df.to_dict(orient="records"):
                primary_key = (
                    str(match["target_primary_catalogue"]),
                    str(match["target_primary_source_id"]),
                )
                star_id = star_key_to_id.get(primary_key)
                if star_id is None:
                    continue
                source_key_to_id[(str(match["catalogue_a"]), str(match["identifier_a"]))] = star_id
                source_key_to_id[(str(match["catalogue_b"]), str(match["identifier_b"]))] = star_id

            # Rebuild cross-matches & fact measurements idempotently for current snapshot
            db.query(StarCrossMatch).delete()
            if not cross_df.empty:
                for cm in cross_df.to_dict(orient="records"):
                    tkey = (
                        str(cm["target_primary_catalogue"]),
                        str(cm["target_primary_source_id"]),
                    )
                    sid = star_key_to_id.get(tkey)
                    if sid is None:
                        continue
                    db.add(
                        StarCrossMatch(
                            star_id=sid,
                            catalogue_a=cm["catalogue_a"],
                            identifier_a=cm["identifier_a"],
                            catalogue_b=cm["catalogue_b"],
                            identifier_b=cm["identifier_b"],
                            angular_separation_arcsec=float(cm["angular_separation_arcsec"]),
                            magnitude_diff=_clean_val(cm.get("magnitude_diff")),
                            proper_motion_corrected=bool(cm.get("proper_motion_corrected", True)),
                            match_quality_grade=cm["match_quality_grade"],
                            match_score=float(cm["match_score"]),
                        )
                    )

            # Populate fact_star_measurements from Silver sources idempotently
            db.query(FactStarMeasurement).delete()
            for cat_code, sdf in silver_frames.items():
                cid = catalogue_id_map.get(cat_code)
                if cid is None:
                    continue
                for row in sdf.to_dict(orient="records"):
                    key = (cat_code, str(row["primary_source_id"]))
                    sid = source_key_to_id.get(key)
                    if sid is None:
                        continue
                    db.add(
                        FactStarMeasurement(
                            star_id=sid,
                            catalogue_id=cid,
                            source_identifier=str(row["primary_source_id"]),
                            ra_deg=float(row["ra_orig_deg"]),
                            dec_deg=float(row["dec_orig_deg"]),
                            reference_epoch=float(row["reference_epoch"]),
                            apparent_mag=_clean_val(row.get("apparent_mag")),
                            mag_band=_clean_val(row.get("mag_band")),
                            parallax_mas=_clean_val(row.get("parallax_mas")),
                            parallax_error_mas=_clean_val(row.get("parallax_error_mas")),
                            pmra_mas_yr=_clean_val(row.get("pmra_mas_yr")),
                            pmdec_mas_yr=_clean_val(row.get("pmdec_mas_yr")),
                            spectral_type=_clean_val(row.get("spectral_type")),
                            dataset_version=str(row.get("dataset_version", "v1")),
                        )
                    )

        elapsed = round(time.perf_counter() - t0, 3)
        with warehouse_session() as db:
            run = db.get(FactPipelineRun, run_id)
            if run:
                run.status = "success"
                run.finished_at = datetime.now(timezone.utc)
                run.duration_seconds = elapsed
                run.records_transformed = int(len(gold_df))
                run.metadata_json = json.dumps(
                    {
                        "gold_parquet": str(gold_path),
                        "cross_match_parquet": str(cross_path) if cross_path else None,
                        "summary": summary,
                    }
                )

        summary["gold_parquet"] = str(gold_path)
        summary["duration_seconds"] = elapsed
        return summary

    except Exception as exc:
        elapsed = round(time.perf_counter() - t0, 3)
        with warehouse_session() as db:
            run = db.get(FactPipelineRun, run_id)
            if run:
                run.status = "failed"
                run.finished_at = datetime.now(timezone.utc)
                run.duration_seconds = elapsed
                run.error_message = str(exc)
        raise
