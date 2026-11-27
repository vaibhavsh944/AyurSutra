"""Pytest shared configuration and fixtures for AyurSutra tests."""

from collections.abc import Generator
import socket
import subprocess
import time

import pytest
from backend.app.core.config import get_settings
from backend.app.db.session import SyncSessionLocal
from fastapi.testclient import TestClient
from backend.app.main import app
from sqlalchemy.orm import Session


@pytest.fixture(scope="session", autouse=True)
def ensure_db_ready():
    """Ensure Docker Desktop and Postgres on port 5439 are awake and accepting connections."""
    settings = get_settings()
    from backend.app.db.session import sync_engine
    sync_engine.dispose()
    # Trigger docker CLI once to ensure Docker Desktop is awake
    try:
        subprocess.run("docker ps", shell=True, capture_output=True, timeout=10)
    except Exception:
        pass

    for _ in range(25):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(1.0)
        try:
            s.connect((settings.DB_HOST, settings.DB_PORT))
            s.close()
            return
        except Exception:
            time.sleep(1)
        finally:
            s.close()


@pytest.fixture
def db() -> Generator[Session, None, None]:
    """Provide a thread-local synchronous SQLAlchemy session for testing."""
    session: Session = SyncSessionLocal()
    from backend.app.models.procedure import Procedure
    from backend.app.models.scheduling import Resource
    from backend.app.services.demo_service import seed_phase2_demo_data
    from sqlalchemy import select

    # If demo rooms or procedures are missing, seed demo data for tests
    has_proc = session.scalars(select(Procedure)).first()
    has_rooms = session.scalars(select(Resource).where(Resource.type == "ROOM")).first()
    if not has_proc or not has_rooms:
        seed_phase2_demo_data(session)

    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client() -> TestClient:
    """Provide FastAPI test client."""
    return TestClient(app)
