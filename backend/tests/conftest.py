"""Test fixtures. Tests run against a real PostgreSQL database built by the Alembic migrations.

Set TEST_DATABASE_URL to point elsewhere; the default is a local database named plates_test.
Each test runs inside a transaction that is rolled back, so tests do not see each other's data.
"""

import json
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.orm import Session

from alembic import command
from app.auth.security import hash_password
from app.config import Settings, get_settings
from app.db import get_db
from app.main import create_app
from app.models import User

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://localhost/plates_test"
)
PASSWORD = "correct horse battery staple"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def training_v2() -> dict[str, Any]:
    return load_json(REPO / "training-plan.json")


@pytest.fixture
def meal_v2() -> dict[str, Any]:
    return load_json(REPO / "meal-plan.json")


@pytest.fixture
def training_v1() -> dict[str, Any]:
    return load_json(FIXTURES / "v1" / "training-plan.json")


@pytest.fixture
def meal_v1() -> dict[str, Any]:
    return load_json(FIXTURES / "v1" / "meal-plan.json")


@pytest.fixture(scope="session")
def engine_and_schema() -> Iterator[Any]:
    engine = create_engine(TEST_DATABASE_URL)
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    config.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
    command.upgrade(config, "head")
    yield engine
    engine.dispose()


@pytest.fixture
def connection(engine_and_schema: Any) -> Iterator[Connection]:
    with engine_and_schema.connect() as conn:
        transaction = conn.begin()
        yield conn
        transaction.rollback()


@pytest.fixture
def db(connection: Connection) -> Iterator[Session]:
    # Commits inside the code under test release savepoints; the outer transaction is undone.
    session = Session(
        bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
    )
    yield session
    session.close()


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        database_url=TEST_DATABASE_URL,
        initial_email="lifter@example.com",
        initial_password=PASSWORD,  # type: ignore[arg-type]
        initial_data_dir=REPO,
        cors_origins=["https://app.example.com"],  # type: ignore[arg-type]
        public_base_url="https://api.example.com",
    )


@pytest.fixture
def user(db: Session) -> User:
    user = User(
        email="lifter@example.com", password_hash=hash_password(PASSWORD), timezone="Europe/Warsaw"
    )
    db.add(user)
    db.flush()
    return user


@pytest.fixture
def client(db: Session, settings: Settings) -> Iterator[TestClient]:
    app = create_app(settings, run_bootstrap=False)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def auth(client: TestClient, user: User) -> dict[str, str]:
    response = client.post(
        "/auth/login", json={"email": "lifter@example.com", "password": PASSWORD}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}
