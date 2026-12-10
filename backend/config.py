"""Application configuration for knowUR.STARS."""

from pathlib import Path
from typing import List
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
    DEBUG: bool = True
    HOST: str = "127.0.0.1"
    PORT: int = 8000

    # Security
    SECRET_KEY: str = "dev-knowurstars-secret-key-override-in-production-env"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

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

    # External TAP endpoints
    GAIA_TAP_URL: str = "https://gea.esac.esa.int/tap-server/tap/sync"
    VIZIER_TAP_URL: str = "https://gea.esac.esa.int/tap-server/tap/sync"
    SIMBAD_TAP_URL: str = "https://simbad.cfa.harvard.edu/simbad/sim-tap/sync"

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


settings = Settings()
if settings.APP_ENV.lower() == "production" and settings.SECRET_KEY.startswith("dev-"):
    raise RuntimeError("SECRET_KEY must be explicitly overridden via environment variables in production.")
settings.ensure_directories()
