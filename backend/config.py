"""Application configuration for knowUR.STARS."""

from pathlib import Path
import secrets
from typing import List, Literal
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Centralized settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "knowUR.STARS"
    APP_ENV: str = "development"
    DEBUG: bool = False
    HOST: str = "127.0.0.1"
    PORT: int = 8000

    # Security
    SECRET_KEY: str = ""
    # This app only uses HMAC-SHA256. Keep asymmetric algorithms out of JWT
    # verification to prevent algorithm-confusion configurations.
    JWT_ALGORITHM: Literal["HS256"] = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    PIPELINE_ADMIN_USERNAMES: str = ""

    # Databases (logical separation between operational app DB and analytical warehouse DB)
    DATABASE_URL: str = f"sqlite:///{PROJECT_ROOT / 'storage' / 'knowurstars.db'}"
    WAREHOUSE_DATABASE_URL: str = (
        f"sqlite:///{PROJECT_ROOT / 'storage' / 'knowurstars_warehouse.db'}"
    )

    # Optional MongoDB
    MONGODB_URI: str = ""
    MONGODB_DB: str = "knowurstars"

    # Storage paths
    STORAGE_ROOT: Path = PROJECT_ROOT / "storage"
    UPLOADS_DIR: Path = PROJECT_ROOT / "uploads"
    MAX_UPLOAD_MB: int = 20
    MAX_IMAGE_PIXELS: int = 40_000_000

    # External TAP endpoints
    GAIA_TAP_URL: str = "https://gea.esac.esa.int/tap-server/tap/sync"
    VIZIER_TAP_URL: str = "https://gea.esac.esa.int/tap-server/tap/sync"
    SIMBAD_TAP_URL: str = "https://simbad.cds.unistra.fr/simbad/sim-tap/sync"

    # CORS
    ALLOWED_ORIGINS: str = "http://127.0.0.1:8000,http://localhost:8000"

    # SMTP Email Delivery (used strictly to send password reset codes to user email)
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = "no-reply@knowur.stars"
    SMTP_USE_TLS: bool = True
    SMTP_USE_SSL: bool = False

    # Orchestration & Distributed Processing
    SPARK_MASTER: str = "local[*]"
    AIRFLOW_HOME: Path = PROJECT_ROOT / "airflow"

    @property
    def bronze_dir(self) -> Path:
        return self.STORAGE_ROOT / "bronze"

    @property
    def silver_dir(self) -> Path:
        return self.STORAGE_ROOT / "silver"

    @property
    def gold_dir(self) -> Path:
        return self.STORAGE_ROOT / "gold"

    @property
    def allowed_origins_list(self) -> List[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    @property
    def is_postgres_app(self) -> bool:
        return self.DATABASE_URL.startswith("postgresql")

    @property
    def is_postgres_warehouse(self) -> bool:
        return self.WAREHOUSE_DATABASE_URL.startswith("postgresql")

    def ensure_directories(self) -> None:
        for path in (
            self.STORAGE_ROOT,
            self.bronze_dir,
            self.silver_dir,
            self.gold_dir,
            self.UPLOADS_DIR,
            self.UPLOADS_DIR / "enhanced",
            self.STORAGE_ROOT / "checkpoints",
            self.STORAGE_ROOT / "reports",
        ):
            path.mkdir(parents=True, exist_ok=True)


_SECRET_KEY_PLACEHOLDERS = {
    "change-this-to-a-secure-random-64-char-secret-in-production",
    "dev-knowurstars-secret-key-override-in-production-env",
}


def resolve_secret_key(app_env: str, configured_key: str) -> str:
    """Return a configured strong key, or an ephemeral key for local development only."""
    key = configured_key.strip()
    is_development = app_env.lower() == "development"
    normalized_key = key.casefold()
    is_placeholder = normalized_key in _SECRET_KEY_PLACEHOLDERS or normalized_key.startswith("dev-")

    if is_development and (not key or len(key) < 32 or is_placeholder):
        return secrets.token_urlsafe(48)

    if not key or len(key) < 32 or is_placeholder:
        raise RuntimeError(
            "Set SECRET_KEY to a unique random value of at least 32 characters "
            "outside development."
        )
    return key


settings = Settings()
settings.SECRET_KEY = resolve_secret_key(settings.APP_ENV, settings.SECRET_KEY)
settings.ensure_directories()
