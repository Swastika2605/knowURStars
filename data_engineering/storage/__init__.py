"""Storage configuration for Bronze, Silver, and Gold medallion layers."""

from pathlib import Path
from backend.config import settings

BRONZE_DIR: Path = settings.bronze_dir
SILVER_DIR: Path = settings.silver_dir
GOLD_DIR: Path = settings.gold_dir
CHECKPOINTS_DIR: Path = settings.STORAGE_ROOT / "checkpoints"
REPORTS_DIR: Path = settings.STORAGE_ROOT / "reports"
