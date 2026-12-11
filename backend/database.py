"""Database engine and session management.

Maintains logical separation between:
1. Operational database (users, authentication, user observations)
2. Analytical warehouse database (catalogued stars, constellations, measurements, pipeline runs, data quality)
"""

from contextlib import contextmanager
from typing import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from backend.config import settings


class AppBase(DeclarativeBase):
    """Base for operational application ORM models."""


class WarehouseBase(DeclarativeBase):
    """Base for analytical data warehouse ORM models."""


def _make_engine(url: str):
    connect_args = {"check_same_thread": False, "timeout": 30.0} if url.startswith("sqlite") else {}
    engine = create_engine(url, connect_args=connect_args, pool_pre_ping=True)
    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA busy_timeout=15000;")
            cursor.close()

    return engine


app_engine = _make_engine(settings.DATABASE_URL)
warehouse_engine = _make_engine(settings.WAREHOUSE_DATABASE_URL)

AppSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=app_engine)
WarehouseSessionLocal = sessionmaker(
    autocommit=False, autoflush=False, bind=warehouse_engine
)


def get_app_db() -> Generator[Session, None, None]:
    db = AppSessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_warehouse_db() -> Generator[Session, None, None]:
    db = WarehouseSessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def app_session() -> Generator[Session, None, None]:
    db = AppSessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@contextmanager
def warehouse_session() -> Generator[Session, None, None]:
    db = WarehouseSessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def init_databases() -> None:
    """Create all operational and warehouse tables if they do not exist."""
    from sqlalchemy import text
    import backend.database_models.user_model  # noqa: F401
    import backend.database_models.observation_model  # noqa: F401
    import backend.database_models.share_model  # noqa: F401
    import backend.database_models.star_model  # noqa: F401
    import backend.database_models.catalogue_model  # noqa: F401
    import backend.database_models.pipeline_model  # noqa: F401

    AppBase.metadata.create_all(bind=app_engine)
    WarehouseBase.metadata.create_all(bind=warehouse_engine)

    # Render and other managed PostgreSQL providers may start without PostGIS
    # enabled, while the warehouse schema includes spatial indexes.
    if settings.is_postgres_warehouse:
        with warehouse_engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis;"))

    # Non-destructive column migration for existing local databases
    with app_engine.begin() as conn:
        if settings.is_postgres_app:
            conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS age INTEGER;"))
            conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS birthday DATE;"))
            conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar_id VARCHAR(32) NOT NULL DEFAULT 'initial';"))
            conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS token_version INTEGER NOT NULL DEFAULT 1;"))
            conn.execute(text("ALTER TABLE password_reset_tokens ADD COLUMN IF NOT EXISTS failed_attempts INTEGER NOT NULL DEFAULT 0;"))
            conn.execute(text("ALTER TABLE user_observations ADD COLUMN IF NOT EXISTS guest_session_hash VARCHAR(64);"))
            conn.execute(text("ALTER TABLE user_observations ADD COLUMN IF NOT EXISTS journal_json TEXT;"))
            conn.execute(text("ALTER TABLE user_observations ADD COLUMN IF NOT EXISTS match_summary_json TEXT;"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_user_observations_guest_session_hash ON user_observations (guest_session_hash);"))
        else:
            cols = {
                row[1]
                for row in conn.execute(text("PRAGMA table_info(users);")).fetchall()
            }
            if "age" not in cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN age INTEGER;"))
            if "birthday" not in cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN birthday DATE;"))
            if "avatar_id" not in cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN avatar_id VARCHAR(32) NOT NULL DEFAULT 'initial';"))
            if "token_version" not in cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 1;"))
            observation_cols = {
                row[1]
                for row in conn.execute(text("PRAGMA table_info(user_observations);")).fetchall()
            }
            if "guest_session_hash" not in observation_cols:
                conn.execute(text("ALTER TABLE user_observations ADD COLUMN guest_session_hash VARCHAR(64);"))
            if "journal_json" not in observation_cols:
                conn.execute(text("ALTER TABLE user_observations ADD COLUMN journal_json TEXT;"))
            if "match_summary_json" not in observation_cols:
                conn.execute(text("ALTER TABLE user_observations ADD COLUMN match_summary_json TEXT;"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_user_observations_guest_session_hash ON user_observations (guest_session_hash);"))
            prt_cols = {
                row[1]
                for row in conn.execute(text("PRAGMA table_info(password_reset_tokens);")).fetchall()
            }
            if "failed_attempts" not in prt_cols:
                conn.execute(text("ALTER TABLE password_reset_tokens ADD COLUMN failed_attempts INTEGER NOT NULL DEFAULT 0;"))
