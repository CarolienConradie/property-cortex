import pytest
from app.infrastructure.analytics import analytics as _analytics_engine
from app.infrastructure.db.base import Base, get_db
from app.main import app
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

TEST_DATABASE_URL = (
    "postgresql+psycopg://property_cortex:property_cortex@localhost:5432/property_cortex_test"
)
ADMIN_DB_URL = "postgresql+psycopg://property_cortex:property_cortex@localhost:5432/postgres"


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


@pytest.fixture(scope="session")
def db_engine():
    admin = create_engine(ADMIN_DB_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text("DROP DATABASE IF EXISTS property_cortex_test"))
        conn.execute(text("CREATE DATABASE property_cortex_test"))
    admin.dispose()

    engine = create_engine(TEST_DATABASE_URL)
    with engine.connect() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis_topology"))
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        conn.commit()
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)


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
