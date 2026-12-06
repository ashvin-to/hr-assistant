"""Offline test fixtures: temp-file SQLite per test, seeded, no network/keys."""

import os
import sys
from collections.abc import Iterator
from pathlib import Path

# Must be set before app.config is imported anywhere.
os.environ["JWT_SECRET"] = "test-only-jwt-secret-that-is-at-least-32-chars-long"
# Hermetic tests: always mock LLM, regardless of a developer's local .env
# (pydantic-settings env vars take precedence over the env file).
os.environ["LLM_PROVIDER"] = "mock"
os.environ["LLM_MODEL"] = ""
for _key in ("GROQ_API_KEY", "GEMINI_API_KEY", "LLM_API_KEY", "LLM_BASE_URL"):
    os.environ.pop(_key, None)
os.environ.setdefault(
    "CORS_ALLOWED_ORIGINS",
    "http://testserver,http://localhost:5173,http://127.0.0.1:5173",
)

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(BACKEND_DIR / "scripts"))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session, sessionmaker  # noqa: E402

import seed as seed_module  # noqa: E402
from app.db import build_engine, get_db  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Base  # noqa: E402

DEMO_PASSWORD = seed_module.DEMO_PASSWORD
PRIYA_EMAIL = "priya.sharma@acme.example"


@pytest.fixture()
def session_factory(tmp_path: Path) -> Iterator[sessionmaker[Session]]:
    url = f"sqlite:///{tmp_path / 'test.db'}"
    engine = build_engine(url)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as db:
        # Shared demo hash keeps the suite fast; production seeding hashes per employee.
        seed_module.seed_database(db, unique_hash_per_employee=False)
    yield factory
    engine.dispose()


@pytest.fixture()
def db(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    with session_factory() as session:
        yield session


@pytest.fixture()
def client(session_factory: sessionmaker[Session]) -> Iterator[TestClient]:
    app = create_app()

    def override_get_db() -> Iterator[Session]:
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, base_url="http://testserver", headers={"Origin": "http://testserver"}) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def login() -> object:
    def _login(client: TestClient, email: str, password: str = DEMO_PASSWORD):
        return client.post("/auth/login", json={"email": email, "password": password})

    return _login
