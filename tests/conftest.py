"""Keep the test suite isolated from local application databases and uploads."""

import os
import tempfile
from pathlib import Path


_TEST_RUNTIME = tempfile.TemporaryDirectory(prefix="knowurstars-tests-")
_TEST_ROOT = Path(_TEST_RUNTIME.name)
(_TEST_ROOT / "storage").mkdir(parents=True, exist_ok=True)
(_TEST_ROOT / "uploads").mkdir(parents=True, exist_ok=True)

os.environ.update(
    {
        "APP_ENV": "development",
        "SECRET_KEY": "",
        "DATABASE_URL": f"sqlite:///{_TEST_ROOT / 'storage' / 'app.db'}",
        "WAREHOUSE_DATABASE_URL": f"sqlite:///{_TEST_ROOT / 'storage' / 'warehouse.db'}",
        "STORAGE_ROOT": str(_TEST_ROOT / "storage"),
        "UPLOADS_DIR": str(_TEST_ROOT / "uploads"),
    }
)
