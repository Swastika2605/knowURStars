"""FastAPI application entry point for knowUR.STARS."""

from collections import defaultdict, deque
from contextlib import asynccontextmanager
import threading
import time
import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.config import PROJECT_ROOT, settings
from backend.database import app_session, init_databases
from backend.database_models.observation_model import UserObservation
from backend.services.authentication import (
    GUEST_COOKIE_NAME,
    new_guest_session_token,
)
from backend.utils.file_utils import cleanup_orphaned_uploads
from backend.routes import (
    analytics_routes,
    auth_routes,
    constellation_routes,
    enhancement_routes,
    explorer_routes,
    history_routes,
    image_routes,
    live_routes,
    pipeline_routes,
    provenance_routes,
    quality_routes,
    share_routes,
    star_routes,
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.ensure_directories()
    if settings.APP_ENV.lower() == "production":
        # Production schema setup can contend with live ETL and delay binding the
        # web port past the platform health-check deadline. Apply schema changes
        # as a separate deployment step; never run DDL as part of web startup.
        logger.info("Skipping database DDL and upload cleanup during production startup")
    else:
        init_databases()
        with app_session() as db:
            referenced_paths = {
                path for (path,) in db.query(UserObservation.image_path).all()
            }
            referenced_paths.update(
                path
                for (path,) in db.query(UserObservation.enhanced_image_path)
                .filter(UserObservation.enhanced_image_path.is_not(None))
                .all()
            )
        cleanup_orphaned_uploads(referenced_paths=referenced_paths, max_age_hours=24)
    yield


app = FastAPI(
    title="knowUR.STARS API",
    description="Astronomical Discovery & Data Engineering Platform",
    version="1.0.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def ensure_guest_session_cookie(request, call_next):
    token = request.cookies.get(GUEST_COOKIE_NAME)
    created = (
        not token
        or len(token) != 43
        or not token.isascii()
        or any(not (char.isalnum() or char in "_-") for char in token)
    )
    if created:
        token = new_guest_session_token()
    request.state.guest_session_token = token

    response = await call_next(request)
    if created:
        response.set_cookie(
            key=GUEST_COOKIE_NAME,
            value=token,
            httponly=True,
            secure=settings.APP_ENV.lower() not in {"development", "test"},
            samesite="lax",
            max_age=60 * 60 * 24 * 30,
            path="/",
        )
    return response

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)
_RATE_LOCK = threading.Lock()
_RATE_LIMIT_RULES = {
    "/api/auth/forgot-password": 10,
    "/api/auth/reset-password": 10,
    "/api/auth/login": 25,
    "/api/auth/register": 25,
    "/api/images/upload": 60,
    "/api/pipeline/run": 15,
    "/api/provenance": 120,
}

_CSP_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com; "
    "img-src 'self' data: blob:; "
    "connect-src 'self' ws: wss:; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "object-src 'none'"
)


@app.middleware("http")
async def add_frontend_revalidation_headers(request, call_next):
    path = request.url.path
    rate_limit = _RATE_LIMIT_RULES.get(path)
    rate_bucket_path = path
    if request.method == "POST" and path.startswith("/api/history/") and path.endswith("/share"):
        rate_limit = 12
        rate_bucket_path = "/api/history/*/share"
    elif request.method == "GET" and path.startswith("/api/share/"):
        rate_limit = 120
        rate_bucket_path = "/api/share/*"
    if request.method in {"GET", "POST"} and rate_limit is not None:
        client_ip = request.client.host if request.client else "unknown"
        bucket_key = f"{client_ip}:{rate_bucket_path}"
        now = time.monotonic()
        with _RATE_LOCK:
            dq = _RATE_BUCKETS[bucket_key]
            while dq and now - dq[0] > 60.0:
                dq.popleft()
            if len(dq) >= rate_limit:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded. Please wait briefly before retrying."},
                    headers={"Retry-After": "60"},
                )
            dq.append(now)

    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("X-XSS-Protection", "0")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "geolocation=(self), microphone=(), camera=(self)")
    response.headers.setdefault("Content-Security-Policy", _CSP_POLICY)
    if path == "/pages/share.html" or path.startswith("/api/share/"):
        response.headers["Referrer-Policy"] = "no-referrer"
    if path.startswith(("/api/auth/", "/api/history", "/api/images/", "/api/share/", "/api/provenance", "/uploads/")):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        response.headers["Pragma"] = "no-cache"
    elif path == "/" or path.startswith(("/css/", "/js/", "/pages/")):
        response.headers["Cache-Control"] = "no-cache, must-revalidate"
    return response


# Register API & WebSocket routers
app.include_router(auth_routes.router)
app.include_router(image_routes.router)
app.include_router(quality_routes.router)
app.include_router(enhancement_routes.router)
app.include_router(star_routes.router)
app.include_router(constellation_routes.router)
app.include_router(live_routes.router)
app.include_router(explorer_routes.router)
app.include_router(history_routes.router)
app.include_router(analytics_routes.router)
app.include_router(pipeline_routes.router)
app.include_router(provenance_routes.router)
app.include_router(share_routes.router)


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "database_engine": "PostgreSQL" if settings.is_postgres_warehouse else "SQLite",
    }


# Frontend static assets (observation images are served exclusively via protected routes in image_routes.py)
FRONTEND_DIR = PROJECT_ROOT / "frontend"

if FRONTEND_DIR.exists():
    app.mount("/css", StaticFiles(directory=str(FRONTEND_DIR / "css")), name="css")
    app.mount("/js", StaticFiles(directory=str(FRONTEND_DIR / "js")), name="js")
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIR / "assets")), name="assets")
    app.mount("/pages", StaticFiles(directory=str(FRONTEND_DIR / "pages")), name="pages")


@app.get("/")
def serve_homepage():
    index_path = FRONTEND_DIR / "index.html"
    if index_path.exists():
        return FileResponse(str(index_path))
    return {"message": "knowUR.STARS backend running. Frontend index.html not found."}
