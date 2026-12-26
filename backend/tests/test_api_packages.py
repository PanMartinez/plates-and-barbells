"""The package endpoints, published JSON Schemas, CSV history, and migration drift."""

import csv
import io
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from sqlalchemy import Connection, select
from sqlalchemy.orm import Session

from app.models import Base, SetLog, TemplateItem, WorkoutSession, WorkoutTemplate
from app.models.enums import SessionStatus, SetType


def test_validate_then_import(client: TestClient, auth: dict[str, str], training_v1: Any) -> None:
    report = client.post("/packages/validate", json=training_v1, headers=auth).json()
    assert report["valid"] and report["migrated"]
    assert (report["version_in"], report["version_current"]) == (1, 2)
    assert report["preview"]["action"] == "create"
    assert report["summary"]["exercise"] == {"create": 28}
    assert client.get("/programs", headers=auth).json() == []

    imported = client.post("/packages/import", json=training_v1, headers=auth)
    assert imported.status_code == 200
    [program] = client.get("/programs", headers=auth).json()
    assert program["id"] == imported.json()["id"] and program["is_active"]


def test_invalid_import_returns_the_report(
    client: TestClient, auth: dict[str, str], meal_v2: Any
) -> None:
    meal_v2["days"][0]["meals"][0]["recipe"] = "missing"
    response = client.post("/packages/import", json=meal_v2, headers=auth)
    assert response.status_code == 422
    [error] = response.json()["errors"]
    assert error["path"] == "days[0].meals[0].recipe" and error["fix"]
    assert client.get("/meal-plans", headers=auth).json() == []


def test_export_endpoints(
    client: TestClient, auth: dict[str, str], training_v2: Any, meal_v2: Any
) -> None:
    program_id = client.post("/packages/import", json=training_v2, headers=auth).json()["id"]
    plan_id = client.post("/packages/import", json=meal_v2, headers=auth).json()["id"]
    program = client.get(f"/programs/{program_id}/export", headers=auth)
    assert program.headers["content-disposition"].endswith(
        'filename="strength_2027.training-plan.json"'
    )
    assert program.json()["exercises"][0]["id"] == "push_up"
    meals = client.get(f"/meal-plans/{plan_id}/export", headers=auth)
    assert meals.json()["id"] == "weekly_menu_2650"
    missing = "00000000-0000-0000-0000-000000000000"
    assert client.get(f"/programs/{missing}/export", headers=auth).status_code == 404
    assert len(client.get("/exercises", headers=auth).json()) == 28


@pytest.mark.parametrize(
    ("fmt", "fixture"), [("training-plan", "training_v2"), ("meal-plan", "meal_v2")]
)
def test_published_schema_accepts_the_real_plans(
    client: TestClient, fmt: str, fixture: str, request: pytest.FixtureRequest
) -> None:
    index = client.get("/schemas").json()
    assert index[fmt] == f"https://api.example.com/schemas/{fmt}/v2.json"
    response = client.get(f"/schemas/{fmt}/v2.json")  # public: no token
    assert response.status_code == 200
    schema = response.json()
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    package = request.getfixturevalue(fixture)
    assert list(validator.iter_errors(package)) == []
    package["unexpected"] = 1
    assert list(validator.iter_errors(package))


def test_unknown_schema_version(client: TestClient) -> None:
    assert client.get("/schemas/training-plan/v1.json").status_code == 404
    assert client.get("/schemas/workout/v2.json").status_code == 404


def test_history_csv(
    client: TestClient, auth: dict[str, str], db: Session, user: Any, training_v2: Any
) -> None:
    client.post("/packages/import", json=training_v2, headers=auth)
    template = db.scalars(select(WorkoutTemplate).where(WorkoutTemplate.key == "gym_a")).one()
    row = db.scalars(
        select(TemplateItem).where(
            TemplateItem.template_id == template.id, TemplateItem.key == "chest_supported_row"
        )
    ).one()
    started = datetime(2027, 1, 4, 23, 30, tzinfo=UTC)  # already 5 January in Warsaw
    session = WorkoutSession(
        user_id=user.id,
        program_id=template.program_id,
        template_id=template.id,
        template_name=template.name,
        program_week=1,
        started_at=started,
        status=SessionStatus.completed,
    )
    db.add(session)
    db.flush()
    for number, (set_type, weight, rir) in enumerate(
        [(SetType.warmup, 20, None), (SetType.working, 42.5, 2)], start=1
    ):
        db.add(
            SetLog(
                user_id=user.id,
                session_id=session.id,
                template_item_id=row.id,
                exercise_id=row.exercise_id,
                set_number=number,
                set_type=set_type,
                weight=Decimal(str(weight)),
                reps=10,
                rir=rir,
                performed_at=started,
            )
        )
    db.flush()

    response = client.get("/exports/history.csv", headers=auth)
    assert response.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(response.text)))
    assert len(rows) == 2
    assert rows[0]["local_date"] == "2027-01-05"
    assert (rows[1]["exercise_id"], rows[1]["weight"], rows[1]["units"], rows[1]["rir"]) == (
        "chest_supported_row",
        "42.5",
        "kg",
        "2",
    )
    assert rows[0]["rir"] == "" and rows[0]["set_type"] == "warmup"


def test_models_match_the_migrations(connection: Connection) -> None:
    context = MigrationContext.configure(connection, opts={"compare_type": True})
    assert compare_metadata(context, Base.metadata) == []
