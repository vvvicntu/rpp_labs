"""Test database and FastAPI client fixtures."""
import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


@pytest.fixture(scope="session")
def app_context():
    os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
    from app.db import Base, get_session
    from app.main import app
    from app.models import VacationHistory, VacationRequest

    return {
        "app": app,
        "Base": Base,
        "get_session": get_session,
        "VacationHistory": VacationHistory,
        "VacationRequest": VacationRequest,
    }


@pytest.fixture(scope="session")
def test_engine(app_context):
    database_url = os.getenv("DATABASE_URL", "sqlite+pysqlite:///:memory:")
    engine_options = {"pool_pre_ping": True}
    if database_url.startswith("sqlite"):
        engine_options["connect_args"] = {"check_same_thread": False}
        if ":memory:" in database_url:
            engine_options["poolclass"] = StaticPool
    engine = create_engine(database_url, **engine_options)
    app_context["Base"].metadata.create_all(bind=engine)
    yield engine
    app_context["Base"].metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture
def client(test_engine, app_context):
    testing_sessions = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)
    app = app_context["app"]
    get_session = app_context["get_session"]
    history_model = app_context["VacationHistory"]
    request_model = app_context["VacationRequest"]

    def override_get_session():
        with testing_sessions() as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session
    with testing_sessions.begin() as session:
        session.execute(delete(history_model))
        session.execute(delete(request_model))
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
