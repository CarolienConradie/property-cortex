import os
from pathlib import Path

import pytest
from app.infrastructure.analytics import analytics as _analytics_engine
from app.infrastructure.db.base import get_db
from app.main import app
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

# Overridable, because the port is not always free: 5432 usually belongs to
# whatever else is running locally, and the suite drops and recreates its
# database, which is not something to point at a server by accident.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://property_cortex:property_cortex@localhost:5432/property_cortex_test",
)
# Same server, the `postgres` maintenance database, for the DROP/CREATE.
ADMIN_DB_URL = TEST_DATABASE_URL.rsplit("/", 1)[0] + "/postgres"
TEST_DATABASE_NAME = TEST_DATABASE_URL.rsplit("/", 1)[1]
REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session", autouse=True)
def isolated_duckdb(tmp_path_factory):
    """Point the analytics engine at a throwaway DuckDB file.

    DuckDB is single-writer, so a running dev server holds the lock on
    ``data/analytics.duckdb``. Without this, the app lifespan (which eagerly
    opens ``analytics.conn``) fails to acquire the lock and every TestClient
    test errors. A per-session temp file lets the suite run alongside the server.
    """
    if _analytics_engine._conn is not None:
        _analytics_engine._conn.close()
    _analytics_engine._conn = None
    _analytics_engine.db_path = tmp_path_factory.mktemp("duckdb") / "test_analytics.duckdb"
    yield
    if _analytics_engine._conn is not None:
        _analytics_engine._conn.close()
        _analytics_engine._conn = None


def alembic_config(url: str):
    """An Alembic config pointed at `url`, resolved from the repo root.

    Built here rather than read from alembic.ini's `sqlalchemy.url`, which names
    the development database — running the suite must never touch it.
    """
    from alembic.config import Config

    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(REPO_ROOT / "alembic"))
    config.set_main_option("sqlalchemy.url", url)
    return config


@pytest.fixture(scope="session")
def db_engine():
    """A test database built the way a real one is: by running the migrations.

    This used to call `Base.metadata.create_all`, which meant no test ever
    executed a migration. Model and migration could then drift apart
    indefinitely, and they had: five tables the API queries existed in neither,
    because each was created ad hoc by whichever script happened to run first.
    Building from `alembic upgrade head` makes that drift a test failure.
    """
    from alembic import command

    admin = create_engine(ADMIN_DB_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{TEST_DATABASE_NAME}"'))
        conn.execute(text(f'CREATE DATABASE "{TEST_DATABASE_NAME}"'))
    admin.dispose()

    engine = create_engine(TEST_DATABASE_URL)
    with engine.connect() as conn:
        # postgis and vector only: migration 001 creates what it needs, but
        # both are extensions the image must already provide, so failing here
        # gives a clearer error than failing inside a migration.
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        conn.commit()

    command.upgrade(alembic_config(TEST_DATABASE_URL), "head")

    yield engine
    engine.dispose()


@pytest.fixture
def db_session(db_engine):
    connection = db_engine.connect()
    transaction = connection.begin()
    session = sessionmaker(bind=connection)()
    yield session
    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


# What the collection actually found, for tests/test_readme_counts.py. Recorded
# here because pytest knows the number exactly and nothing else does: five test
# files use @parametrize, so counting `def test_` in the source undercounts.
COLLECTED: dict[str, object] = {}


def pytest_collection_modifyitems(session, config, items):
    COLLECTED["count"] = len(items)
    COLLECTED["files"] = {item.path.name for item in items if hasattr(item, "path")}
