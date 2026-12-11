# knowUR.STARS

### *Look Up. Discover. Know Your Stars.*

A full-stack **Astronomical Discovery & Data Engineering Platform** combining computer vision, astronomical plate solving, real-time WebSocket camera exploration, and a Medallion (Bronze / Silver / Gold) astronomical data engineering pipeline powered by **ESA Gaia DR3**, **Hipparcos (I/239)**, and **CDS SIMBAD**.

---

## 1. Problem Statement & Objectives

Conventional stargazing apps treat celestial identification as an opaque lookup without exposing how astronomical data is ingested, cleaned, cross-matched across epochs, or validated. **knowUR.STARS** bridges both worlds through two interconnected systems:

1. **System A — Astronomical Discovery Platform**:
   - Upload night-sky photographs (`JPG`, `JPEG`, `PNG`, `WebP`) with drag-and-drop and progress tracking.
   - Assess 7 objective image quality metrics (resolution, sharpness, MAD noise, background brightness, contrast, star visibility, motion-blur anisotropy) prior to identification.
   - Apply astronomy-safe image enhancement (sky-gradient flattening, bilateral denoising, CLAHE, unsharp masking, optional deterministic PyTorch Richardson–Lucy deconvolution) while preserving original files, measuring centroid drift, and flagging artefact risks.
   - Detect point sources with OpenCV sub-pixel centroiding and PSF roundness/SNR filtering.
   - Solve star patterns via scale- and rotation-invariant triangle invariants + gnomonic (`TAN`) plate solving against J2000 reference constellations.
   - Explore the sky live via browser camera + WebSockets with smart camera-quality monitoring and adaptive frame sampling (live footage is processed in volatile memory only).
   - Inspect individual catalogued stars, constellations, observation history, and an Astronomy Learning Centre.

2. **System B — Astronomical Data Engineering Platform**:
   - Automated TAP/ADQL ingestion from **Gaia DR3**, **Hipparcos (I/239)**, and **SIMBAD** with retries, backoff, and rate-limit politeness.
   - **Medallion Architecture**:
     - **Bronze**: Immutable raw CSV snapshots with SHA-256 checksums and metadata JSON sidecars.
     - **Silver**: Cleaned, standardized, J2000 proper-motion-propagated, deduplicated **Parquet** datasets with automated data quality gates.
     - **Gold**: Cross-catalogue integrated **Parquet** + analytical warehouse (`dim_*` and `fact_*` tables) preserving original identifiers (`gaia_source_id`, `hip_id`, `simbad_main_id`) and cross-match provenance (`star_cross_matches`).
   - Incremental checkpointing (`ingestion_checkpoints`), Apache Airflow DAGs, PySpark distributed processing modules, and SQL-backed Astronomical Data Insights.

---

## 2. System Architecture

```mermaid
flowchart LR
    subgraph Sources["Astronomical Data Sources (TAP/ADQL)"]
        G["ESA Gaia DR3"]
        H["Hipparcos I/239"]
        S["CDS SIMBAD"]
    end

    subgraph SystemB["System B: Data Engineering Platform"]
        B["Bronze Layer (Immutable CSV + SHA-256)"]
        Si["Silver Layer (Cleaned J2000 Parquet + DQ Gate)"]
        Go["Gold Layer (Integrated Parquet + Cross-Matches)"]
        WH[("Analytical Warehouse (dim_* / fact_*)")]
        AF["Airflow DAGs & PySpark Jobs"]
    end

    subgraph SystemA["System A: Astronomical Discovery Platform"]
        FE["HTML5 / CSS3 / Vanilla JS / Canvas / SVG"]
        API["FastAPI REST & WebSocket Server"]
        CV["Quality -> Enhancement -> Star Detection -> Plate Solver"]
        APPDB[("Operational DB (Users & Observations)")]
    end

    G --> B
    H --> B
    S --> B
    B --> Si --> Go --> WH
    AF -. orchestrates .-> B
    AF -. orchestrates .-> Si
    AF -. orchestrates .-> Go
    FE <--> API
    API <--> CV
    CV <--> WH
    API <--> APPDB
    API <--> WH
```

---

## 3. Technology Stack & Architectural Decisions

| Layer | Technology | Rationale |
|---|---|---|
| **Frontend** | HTML5, CSS3, Vanilla JS, Canvas API, SVG, Fetch, WebSockets | Zero-framework architecture per project specification; full low-level control over star overlays, zoom/pan, and live camera canvas rendering. |
| **Backend** | Python 3.14, FastAPI, Pydantic v2, Uvicorn, WebSockets | High-performance async REST + WebSocket APIs with strict schema validation and automatic OpenAPI docs. |
| **CV & Image Processing** | OpenCV, Pillow, SciPy (`cKDTree`), NumPy, PyTorch | Classical astronomical CV (background flattening, MAD noise, sub-pixel centroiding, triangle matching) with optional deterministic PyTorch deconvolution. Star detection does not currently use a trained neural network. |
| **Data Engineering** | Pandas, PyArrow (Parquet), SQLAlchemy, PySpark, Apache Airflow | Columnar Snappy Parquet for analytical storage; cKDTree proper-motion-aware cross-matching; Airflow DAGs & PySpark jobs ready for cluster/Docker scale-out. |
| **Databases** | SQLite (local zero-config dev) / PostgreSQL + PostGIS (Docker/prod) | Logically separated operational (`users`, `user_observations`) and warehouse (`dim_*`, `fact_*`) databases; PostGIS GIST spatial indexing DDL included in `data_engineering/warehouse/`. |

> **Runtime Honesty Note**: Image detection and constellation identification use deterministic computer-vision and geometric matching methods; there is no trained neural network in the inference path. Optional image enhancement uses deterministic Richardson–Lucy deconvolution. In local development without Docker/PostgreSQL/Java/Airflow daemons installed, the application uses SQLite and Pandas/PyArrow in-process ETL.

---

## 4. Data Sources & Attribution

- **ESA Gaia DR3** (`https://gea.esac.esa.int/tap-server/tap/sync`, table `gaiadr3.gaia_source`): Reference epoch J2016.0. Attribution: European Space Agency (ESA) mission Gaia, processed by DPAC.
- **Hipparcos Main Catalogue** (ESA 1997, I/239, `public.hipparcos`): Reference epoch J1991.25. Attribution: ESA SP-1200 / CDS VizieR.
- **CDS SIMBAD** (`https://simbad.cfa.harvard.edu/simbad/sim-tap/sync`): Reference epoch J2000.0. Attribution: Wenger et al. 2000, A&AS 143, 9, CDS Strasbourg.
- **IAU Constellation Patterns** (`backend/data/constellations.json`): Authentic J2000 bright-star stick-figure coordinates and Hipparcos identifiers.

---

## 5. Computer Vision & Plate-Solving Workflow

1. **Image Quality Assessment** (`backend/services/quality_assessment.py`): Evaluates resolution, Laplacian sharpness, MAD noise $\sigma$, sky background median, P99.5–P10 contrast, preliminary star peaks, and PSF anisotropy.
2. **Optional Image Enhancement** (`backend/services/image_enhancement.py`): Applies bilateral denoising, morphological sky-background flattening, L-channel CLAHE, mild unsharp sharpening, and optional deterministic PyTorch Richardson–Lucy deconvolution (`backend/models/image_restoration.py`). Measures centroid drift and flags new unverified peaks.
3. **Star Detection & Filtering** (`backend/services/star_detection.py`, `star_filtering.py`): Extracts sub-pixel intensity-weighted centroids, FWHM, SNR, and PSF radial symmetry (`evaluate_psf_symmetry`), rejecting hot pixels and low-SNR noise.
4. **Constellation Identification & Plate Solving** (`backend/services/pattern_matching.py`, `plate_solver.py`): Projects reference constellation stars onto a gnomonic tangent plane, matches scale- and rotation-invariant triangle side ratios $(s_1/s_3, s_2/s_3)$ via `cKDTree`, fits a 2D similarity transform, converts pixel coordinates back to J2000 $(\alpha, \delta)$, and links stars to `dim_star`.
5. **Separated Confidences** (`backend/services/confidence_calculation.py`): Reports **Image Quality Score** (0–100), **Star Detection Confidence** (0–1), and **Constellation Match Confidence** (0–1) independently.

---

## 6. Installation & Quick Start

```bash
# 1. Create and activate virtual environment
python3 -m venv .venv
source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment
cp .env.example .env

# 4. Ingest real astronomical data (Gaia DR3, Hipparcos, SIMBAD) & build Bronze/Silver/Gold warehouse
python scripts/run_etl.py --mode full

# 5. Start the FastAPI + Frontend server
uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

Open `http://127.0.0.1:8000` in your browser. Interactive API docs are available at `http://127.0.0.1:8000/docs`.

### Docker Compose (PostgreSQL + PostGIS + Airflow)

Before starting Compose, set `POSTGRES_PASSWORD` and `SECRET_KEY` in `.env` to unique generated values (for example, `openssl rand -hex 32`). For production, also set `APP_ENV=production`, `DEBUG=false`, and `ALLOWED_ORIGINS` to your HTTPS site origin. The application rejects weak production signing keys and uses secure cookies outside development. Set `PIPELINE_ADMIN_USERNAMES` to the comma-separated usernames allowed to trigger ETL runs through the API. The database, API, and Airflow ports bind to localhost.

```bash
docker compose up -d
```

To populate the catalogue warehouse after services are healthy, run the bright-star Medallion pipeline:

```bash
docker compose exec backend python scripts/run_etl.py --mode full
```

The current connectors fetch bounded bright-star samples from public TAP services (no API key required), then build Bronze, Silver, and Gold data. The run needs outbound access to the configured services. Avoid `--force` unless you intend to download and rebuild the snapshots again.

The Compose API is available at `http://127.0.0.1:8001` and Airflow at `http://127.0.0.1:8080`. Set `BACKEND_HOST_PORT` in `.env` to change the API's host port.

### Render demo deployment

This repository includes a Render Blueprint at `render.yaml`. Push the project to GitHub, then in Render choose **New → Blueprint** and select the repository. The Blueprint creates one Docker web service and a private managed PostgreSQL database; the operational and warehouse tables share that database while remaining separate SQLAlchemy metadata sets. Set `PIPELINE_ADMIN_USERNAMES` to the username you will register with, then apply the Blueprint. Render generates `SECRET_KEY` and provides HTTPS and the `/api/health` check.

After the first deploy, register the matching admin username and trigger one full ETL run from **Data Insights → Run Pipeline** (or the authenticated `POST /api/pipeline/run?mode=full` endpoint). This loads the catalogue into the persistent database. Do not set `force_download=true` unless you intend to re-fetch source data.

The included Blueprint uses Render's free plans for a portfolio preview. Free web services sleep after 15 minutes without traffic and lose uploaded files on restart; free PostgreSQL is limited to 1 GB and expires after 30 days. Treat it as a temporary demo, not persistent hosting. Review current [Render free service limits](https://render.com/docs/free) and [pricing](https://render.com/pricing) before applying. For a lasting public demo, switch to paid compute and database plans and attach persistent storage for user uploads.

---

## 7. Key API Endpoints

| Method & Path | Purpose |
|---|---|
| `GET /api/health` | Service health & active database engine |
| `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me` | JWT + bcrypt authentication |
| `POST /api/images/upload` | Upload & validate image + run quality assessment |
| `POST /api/enhance` | Enhance photograph + compare before/after quality & centroid drift |
| `POST /api/stars/detect/{observation_id}` | Detect & filter stars |
| `POST /api/constellations/identify/{observation_id}` | Run triangle pattern matching & plate solver |
| `WS /ws/live-sky` | Real-time WebSocket live camera frame quality & sky overlay |
| `GET /api/explorer/stars`, `GET /api/explorer/stars/{star_id}` | Search Gold star catalogue & cross-match provenance |
| `GET /api/explorer/constellations` | List IAU constellations & J2000 patterns |
| `GET /api/history`, `DELETE /api/history/{observation_id}` | Observation archive management |
| `GET /api/analytics/overview` | Live SQL astronomical insights |
| `GET /api/pipeline/status`, `POST /api/pipeline/run` | Internal pipeline execution status & ETL trigger |

---

## 8. Running Tests

```bash
python scripts/prepare_dataset.py
pytest -v
```

Test suites cover image quality assessment, image enhancement centroid preservation, sub-pixel star detection & hot-pixel rejection, multi-FOV/rotation constellation plate solving, Bronze ingestion & checksums, Silver cleaning/epoch propagation/incremental skipping, data quality checks, multi-catalogue cross-matching, and end-to-end FastAPI API flows.
