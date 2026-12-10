"""Multi-catalogue cross-identification and provenance-preserving integration.

Integrates Gaia DR3, Hipparcos, and SIMBAD into a unified Gold star table:
- Uses J2000 proper-motion-propagated coordinates and cKDTree spherical search.
- Checks angular separation AND magnitude consistency before linking records.
- Preserves ALL original catalogue identifiers (gaia_source_id, hip_id, simbad_main_id).
- Records cross-match provenance, angular separation, magnitude delta, and quality grade.
"""

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from backend.utils.coordinate_utils import angular_separation_arcsec
from data_engineering.transformations.coordinate_transform import celestial_to_unit_vectors


def _chord_radius_for_arcsec(arcsec: float) -> float:
    rad = math.radians(arcsec / 3600.0)
    return 2.0 * math.sin(rad / 2.0)


def _grade_match(sep_arcsec: float, mag_diff: Optional[float], candidate_count: int) -> Tuple[str, float]:
    if candidate_count > 1 and sep_arcsec > 2.0:
        return "ambiguous", round(max(0.25, 0.6 - sep_arcsec / 30.0), 3)
    if sep_arcsec <= 1.5 and (mag_diff is None or mag_diff <= 1.0):
        return "A", round(max(0.9, 1.0 - sep_arcsec / 15.0), 3)
    if sep_arcsec <= 5.0 and (mag_diff is None or mag_diff <= 2.0):
        return "B", round(max(0.7, 0.9 - sep_arcsec / 25.0), 3)
    return "C", round(max(0.4, 0.7 - sep_arcsec / 40.0), 3)


def _load_constellation_stars() -> List[Dict[str, Any]]:
    const_path = Path(__file__).resolve().parent.parent.parent / "backend" / "data" / "constellations.json"
    if not const_path.exists():
        return []
    payload = json.loads(const_path.read_text(encoding="utf-8"))
    rows = []
    for c in payload.get("constellations", []):
        for s in c.get("key_stars", []):
            rows.append(
                {
                    "iau_code": c["iau_code"],
                    "hip": int(s["hip"]),
                    "name": s["name"],
                    "ra_deg": float(s["ra_deg"]),
                    "dec_deg": float(s["dec_deg"]),
                    "mag": float(s["mag"]),
                }
            )
    return rows


def integrate_silver_catalogues(
    silver_frames: Dict[str, pd.DataFrame],
    match_radius_arcsec: float = 10.0,
) -> Tuple[pd.DataFrame, pd.DataFrame, Dict[str, Any]]:
    """Cross-match Hipparcos, Gaia DR3, and SIMBAD Silver datasets into Gold stars & cross-matches.

    Hipparcos / Gaia bright stars form the astrometric spine, enriched with SIMBAD
    names & spectral types and constellation reference annotations.
    """
    hip_df = silver_frames.get("hipparcos", pd.DataFrame()).copy()
    gaia_df = silver_frames.get("gaia_dr3", pd.DataFrame()).copy()
    simbad_df = silver_frames.get("simbad", pd.DataFrame()).copy()

    # Order priority for primary spine: Hipparcos (has exact HIP IDs for constellations) + Gaia DR3
    # Start with Hipparcos records if available, then link Gaia DR3 & SIMBAD onto them,
    # and append unmatched Gaia DR3 / SIMBAD records as distinct catalogued stars.
    base_records: List[Dict[str, Any]] = []
    cross_matches: List[Dict[str, Any]] = []

    def _row_to_dict(row: pd.Series) -> Dict[str, Any]:
        return {
            "primary_catalogue": row["primary_catalogue"],
            "primary_source_id": str(row["primary_source_id"]),
            "gaia_source_id": None if pd.isna(row.get("gaia_source_id")) else str(row["gaia_source_id"]),
            "hip_id": None if pd.isna(row.get("hip_id")) else int(row["hip_id"]),
            "simbad_main_id": None if pd.isna(row.get("simbad_main_id")) else str(row["simbad_main_id"]),
            "canonical_name": row.get("canonical_name"),
            "ra_deg": float(row["ra_deg"]),
            "dec_deg": float(row["dec_deg"]),
            "coord_epoch": 2000.0,
            "parallax_mas": None if pd.isna(row.get("parallax_mas")) else float(row["parallax_mas"]),
            "parallax_error_mas": None if pd.isna(row.get("parallax_error_mas")) else float(row["parallax_error_mas"]),
            "distance_pc": None if pd.isna(row.get("distance_pc")) else float(row["distance_pc"]),
            "distance_ly": None if pd.isna(row.get("distance_ly")) else float(row["distance_ly"]),
            "pmra_mas_yr": None if pd.isna(row.get("pmra_mas_yr")) else float(row["pmra_mas_yr"]),
            "pmdec_mas_yr": None if pd.isna(row.get("pmdec_mas_yr")) else float(row["pmdec_mas_yr"]),
            "apparent_mag": None if pd.isna(row.get("apparent_mag")) else float(row["apparent_mag"]),
            "mag_band": row.get("mag_band"),
            "absolute_mag": None if pd.isna(row.get("absolute_mag")) else float(row["absolute_mag"]),
            "color_index": None if pd.isna(row.get("color_index")) else float(row["color_index"]),
            "spectral_type": None if pd.isna(row.get("spectral_type")) else str(row["spectral_type"]),
            "spectral_class": None if pd.isna(row.get("spectral_class")) else str(row["spectral_class"]),
            "teff_k": None if pd.isna(row.get("teff_k")) else float(row["teff_k"]),
            "constellation_iau": None,
            "is_bright_reference": False,
            "dataset_version": str(row.get("dataset_version", "integrated_v1")),
        }

    for _, r in hip_df.iterrows():
        base_records.append(_row_to_dict(r))

    chord_limit = _chord_radius_for_arcsec(match_radius_arcsec)

    # Cross-match Gaia DR3 against existing Hipparcos spine
    if not gaia_df.empty:
        if base_records:
            base_vecs = celestial_to_unit_vectors(
                np.array([x["ra_deg"] for x in base_records]),
                np.array([x["dec_deg"] for x in base_records]),
            )
            tree = cKDTree(base_vecs)
            gaia_vecs = celestial_to_unit_vectors(
                gaia_df["ra_deg"].to_numpy(dtype=float),
                gaia_df["dec_deg"].to_numpy(dtype=float),
            )
            neighbors = tree.query_ball_point(gaia_vecs, r=chord_limit)
        else:
            neighbors = [[] for _ in range(len(gaia_df))]

        matched_base_indices = set()
        for idx, (_, gr) in enumerate(gaia_df.iterrows()):
            cand_indices = neighbors[idx]
            best_idx = None
            best_sep = float("inf")
            best_mag_diff = None
            valid_cands = 0

            g_ra, g_dec = float(gr["ra_deg"]), float(gr["dec_deg"])
            g_mag = None if pd.isna(gr.get("apparent_mag")) else float(gr["apparent_mag"])

            for b_idx in cand_indices:
                if b_idx in matched_base_indices:
                    continue
                b = base_records[b_idx]
                sep = angular_separation_arcsec(g_ra, g_dec, b["ra_deg"], b["dec_deg"])
                mag_diff = (
                    abs(g_mag - b["apparent_mag"])
                    if (g_mag is not None and b["apparent_mag"] is not None)
                    else None
                )
                if sep <= match_radius_arcsec and (mag_diff is None or mag_diff <= 2.5):
                    valid_cands += 1
                    if sep < best_sep:
                        best_sep = sep
                        best_idx = b_idx
                        best_mag_diff = mag_diff

            if best_idx is not None:
                matched_base_indices.add(best_idx)
                b = base_records[best_idx]
                b["gaia_source_id"] = str(gr["primary_source_id"])
                # Enrich with Gaia Teff / Gaia parallax if Hipparcos lacked high-precision parallax
                if b["teff_k"] is None and not pd.isna(gr.get("teff_k")):
                    b["teff_k"] = float(gr["teff_k"])
                if b["parallax_mas"] is None and not pd.isna(gr.get("parallax_mas")):
                    b["parallax_mas"] = float(gr["parallax_mas"])
                    b["parallax_error_mas"] = (
                        None if pd.isna(gr.get("parallax_error_mas")) else float(gr["parallax_error_mas"])
                    )
                    b["distance_pc"] = None if pd.isna(gr.get("distance_pc")) else float(gr["distance_pc"])
                    b["distance_ly"] = None if pd.isna(gr.get("distance_ly")) else float(gr["distance_ly"])

                grade, score = _grade_match(best_sep, best_mag_diff, valid_cands)
                cross_matches.append(
                    {
                        "target_primary_catalogue": b["primary_catalogue"],
                        "target_primary_source_id": b["primary_source_id"],
                        "catalogue_a": b["primary_catalogue"],
                        "identifier_a": b["primary_source_id"],
                        "catalogue_b": "gaia_dr3",
                        "identifier_b": str(gr["primary_source_id"]),
                        "angular_separation_arcsec": round(best_sep, 4),
                        "magnitude_diff": None if best_mag_diff is None else round(best_mag_diff, 4),
                        "proper_motion_corrected": True,
                        "match_quality_grade": grade,
                        "match_score": score,
                    }
                )
            else:
                base_records.append(_row_to_dict(gr))

    # Cross-match SIMBAD against combined spine (to attach common star names & spectral types)
    if not simbad_df.empty:
        if base_records:
            base_vecs = celestial_to_unit_vectors(
                np.array([x["ra_deg"] for x in base_records]),
                np.array([x["dec_deg"] for x in base_records]),
            )
            tree = cKDTree(base_vecs)
            sim_vecs = celestial_to_unit_vectors(
                simbad_df["ra_deg"].to_numpy(dtype=float),
                simbad_df["dec_deg"].to_numpy(dtype=float),
            )
            neighbors = tree.query_ball_point(sim_vecs, r=_chord_radius_for_arcsec(15.0))
        else:
            neighbors = [[] for _ in range(len(simbad_df))]

        for idx, (_, sr) in enumerate(simbad_df.iterrows()):
            cand_indices = neighbors[idx]
            best_idx = None
            best_sep = float("inf")
            best_mag_diff = None
            valid_cands = 0

            s_ra, s_dec = float(sr["ra_deg"]), float(sr["dec_deg"])
            s_mag = None if pd.isna(sr.get("apparent_mag")) else float(sr["apparent_mag"])

            for b_idx in cand_indices:
                b = base_records[b_idx]
                sep = angular_separation_arcsec(s_ra, s_dec, b["ra_deg"], b["dec_deg"])
                mag_diff = (
                    abs(s_mag - b["apparent_mag"])
                    if (s_mag is not None and b["apparent_mag"] is not None)
                    else None
                )
                if sep <= 15.0 and (mag_diff is None or mag_diff <= 2.5):
                    valid_cands += 1
                    if sep < best_sep:
                        best_sep = sep
                        best_idx = b_idx
                        best_mag_diff = mag_diff

            if best_idx is not None:
                b = base_records[best_idx]
                b["simbad_main_id"] = str(sr["primary_source_id"])
                if not pd.isna(sr.get("canonical_name")) and (
                    b["canonical_name"] is None
                    or str(b["canonical_name"]).startswith(("HIP ", "Gaia DR3 "))
                ):
                    b["canonical_name"] = str(sr["canonical_name"])
                if b["spectral_type"] is None and not pd.isna(sr.get("spectral_type")):
                    b["spectral_type"] = str(sr["spectral_type"])
                    b["spectral_class"] = (
                        None if pd.isna(sr.get("spectral_class")) else str(sr["spectral_class"])
                    )
                grade, score = _grade_match(best_sep, best_mag_diff, valid_cands)
                cross_matches.append(
                    {
                        "target_primary_catalogue": b["primary_catalogue"],
                        "target_primary_source_id": b["primary_source_id"],
                        "catalogue_a": b["primary_catalogue"],
                        "identifier_a": b["primary_source_id"],
                        "catalogue_b": "simbad",
                        "identifier_b": str(sr["primary_source_id"]),
                        "angular_separation_arcsec": round(best_sep, 4),
                        "magnitude_diff": None if best_mag_diff is None else round(best_mag_diff, 4),
                        "proper_motion_corrected": True,
                        "match_quality_grade": grade,
                        "match_score": score,
                    }
                )
            else:
                base_records.append(_row_to_dict(sr))

    # Annotate constellation reference key stars by HIP ID (or add if missing)
    const_stars = _load_constellation_stars()
    hip_to_idx = {r["hip_id"]: i for i, r in enumerate(base_records) if r.get("hip_id") is not None}
    for cs in const_stars:
        hip = cs["hip"]
        if hip in hip_to_idx:
            rec = base_records[hip_to_idx[hip]]
            rec["constellation_iau"] = cs["iau_code"]
            rec["is_bright_reference"] = True
            if str(rec["canonical_name"]).startswith(("HIP ", "Gaia DR3 ", "* ")):
                rec["canonical_name"] = cs["name"]
        else:
            # Preserve constellation anchor star from Hipparcos/IAU reference if outside mag slice
            base_records.append(
                {
                    "primary_catalogue": "hipparcos",
                    "primary_source_id": str(hip),
                    "gaia_source_id": None,
                    "hip_id": hip,
                    "simbad_main_id": None,
                    "canonical_name": cs["name"],
                    "ra_deg": cs["ra_deg"],
                    "dec_deg": cs["dec_deg"],
                    "coord_epoch": 2000.0,
                    "parallax_mas": None,
                    "parallax_error_mas": None,
                    "distance_pc": None,
                    "distance_ly": None,
                    "pmra_mas_yr": None,
                    "pmdec_mas_yr": None,
                    "apparent_mag": cs["mag"],
                    "mag_band": "V",
                    "absolute_mag": None,
                    "color_index": None,
                    "spectral_type": None,
                    "spectral_class": None,
                    "teff_k": None,
                    "constellation_iau": cs["iau_code"],
                    "is_bright_reference": True,
                    "dataset_version": "iau_constellation_ref_v1",
                }
            )
            hip_to_idx[hip] = len(base_records) - 1

    gold_df = pd.DataFrame(base_records)
    cross_df = pd.DataFrame(cross_matches)

    summary = {
        "total_gold_stars": int(len(gold_df)),
        "hipparcos_count": int(len(hip_df)),
        "gaia_count": int(len(gaia_df)),
        "simbad_count": int(len(simbad_df)),
        "cross_matches_created": int(len(cross_df)),
        "grade_counts": (
            cross_df["match_quality_grade"].value_counts().to_dict() if not cross_df.empty else {}
        ),
    }
    return gold_df, cross_df, summary
