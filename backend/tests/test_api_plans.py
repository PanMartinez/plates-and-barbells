"""Editing plans as packages, switching and deleting them, and the exercise library."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Ladder, SetLog, Target, TemplateItem
from tests.test_api_workouts import item_of, set_body, start, template_id

CURL = {
    "id": "hammer_curl",
    "name": "Hammer curl",
    "muscle_group": "arms",
    "equipment": "dumbbell",
    "tracking": "weight_reps",
    "increment": 1,
}


@pytest.fixture
def plan(client: TestClient, auth: dict[str, str], training_v2: Any) -> str:
    return client.post("/packages/import", json=training_v2, headers=auth).json()["id"]


def package(client: TestClient, auth: dict[str, str], plan: str) -> Any:
    response = client.get(f"/programs/{plan}/package", headers=auth)
    assert response.status_code == 200, response.text
    return response.json()


def save(client: TestClient, auth: dict[str, str], body: Any, query: str = "") -> str:
    response = client.post(f"/packages/import{query}", json=body, headers=auth)
    assert response.status_code == 200, response.text
    return response.json()["id"]


def exercise_id(client: TestClient, auth: dict[str, str], key: str) -> str:
    return next(e["id"] for e in client.get("/exercises", headers=auth).json() if e["key"] == key)


def test_opening_and_saving_without_changes_changes_nothing(
    client: TestClient, auth: dict[str, str], plan: str
) -> None:
    before = package(client, auth, plan)
    assert save(client, auth, before) == plan
    assert package(client, auth, plan) == before
    assert before["workouts"][0]["items"][0]["id"] == "main_press"


def test_changing_a_slots_exercise_keeps_the_slot_and_its_log(
    client: TestClient, auth: dict[str, str], db: Session, plan: str
) -> None:
    item = item_of(db, "gym_b", "goblet_squat")
    session_id = start(client, auth, template_id(db, "gym_b"))
    set_id = "00000000-0000-4000-8000-000000000001"
    client.put(f"/sessions/{session_id}/sets/{set_id}", json=set_body(item, 1), headers=auth)

    draft = package(client, auth, plan)
    slot = draft["workouts"][1]["items"][0]
    slot["exercise"], slot["alternatives"] = "high_bar_squat", ["goblet_squat"]
    save(client, auth, draft)
    db.expire_all()
    assert db.get_one(TemplateItem, item.id).exercise.key == "high_bar_squat"
    log = db.scalars(select(SetLog)).one()
    assert log.template_item_id == item.id and log.exercise.key == "goblet_squat"
    # The id stays through another round trip.
    assert package(client, auth, plan)["workouts"][1]["items"][0]["id"] == "goblet_squat"


def test_inserting_a_ladder_stage_keeps_you_at_your_exercise(
    client: TestClient, auth: dict[str, str], db: Session, plan: str
) -> None:
    ladder = db.scalars(select(Ladder)).one()
    ladder.current_stage = 2  # incline dumbbell press
    db.commit()
    draft = package(client, auth, plan)
    stages = draft["ladders"][0]["stages"]
    stages.insert(1, {"stage": 0, "earliest_week": 2, "exercise": "incline_db_press"})
    for number, stage in enumerate(stages, 1):
        stage["stage"] = number
    save(client, auth, draft)
    db.expire_all()
    assert db.scalars(select(Ladder)).one().current_stage == 3


def test_a_plan_made_from_scratch(client: TestClient, auth: dict[str, str]) -> None:
    body = {
        "format": "training-plan",
        "version": 2,
        "id": "short_plan",
        "name": "Short plan",
        "start_date": "2027-06-07",
        "weeks": 4,
        "exercises": [CURL],
        "workouts": [
            {
                "id": "workout_1",
                "name": "Arms",
                "items": [{"exercise": "hammer_curl", "sets": 3, "reps": [8, 12]}],
            }
        ],
    }
    new = save(client, auth, body, "?mode=copy")
    assert package(client, auth, new)["workouts"][0]["name"] == "Arms"


def test_switching_and_deleting_plans(
    client: TestClient, auth: dict[str, str], db: Session, plan: str, training_v2: Any
) -> None:
    item = item_of(db, "gym_a", "chest_supported_row")
    session_id = start(client, auth, template_id(db, "gym_a"))
    set_id = "00000000-0000-4000-8000-000000000002"
    client.put(f"/sessions/{session_id}/sets/{set_id}", json=set_body(item, 1), headers=auth)
    other = save(client, auth, training_v2, "?mode=copy")

    assert client.delete(f"/programs/{plan}", headers=auth).status_code == 409
    assert client.post(f"/programs/{other}/activate", headers=auth).json()["is_active"]
    active = [p["id"] for p in client.get("/programs", headers=auth).json() if p["is_active"]]
    assert active == [other]
    assert client.delete(f"/programs/{plan}", headers=auth).status_code == 204
    assert client.get(f"/programs/{plan}/package", headers=auth).status_code == 404
    db.expire_all()
    session = client.get(f"/sessions/{session_id}", headers=auth).json()
    assert session["template_name"] == "Gym A: upper body" and len(session["sets"]) == 1
    assert db.scalars(select(Target)).all() == []


def test_the_exercise_library(client: TestClient, auth: dict[str, str]) -> None:
    created = client.post("/exercises", json=CURL, headers=auth)
    assert created.status_code == 201
    eid = created.json()["id"]
    again = client.post("/exercises", json=CURL | {"id": "other"}, headers=auth)
    assert again.status_code == 409 and "already exists" in again.json()["detail"]

    edited = CURL | {"increment": 2, "tracking": "bodyweight_reps", "garmin_name": "CURL"}
    body = client.put(f"/exercises/{eid}", json=edited, headers=auth).json()
    assert (body["increment"], body["garmin_name"]) == (2, "CURL")

    assert client.delete(f"/exercises/{eid}", headers=auth).status_code == 204
    assert client.get("/exercises", headers=auth).json() == []
    restored = client.post("/exercises", json=edited, headers=auth)
    assert restored.status_code == 201 and restored.json()["id"] == eid


def test_an_exercise_in_a_plan_is_protected(
    client: TestClient, auth: dict[str, str], plan: str, training_v2: Any
) -> None:
    eid = exercise_id(client, auth, "face_pull")
    face_pull = next(e for e in training_v2["exercises"] if e["id"] == "face_pull")
    assert client.delete(f"/exercises/{eid}", headers=auth).status_code == 409
    timed = client.put(f"/exercises/{eid}", json=face_pull | {"tracking": "time"}, headers=auth)
    assert timed.status_code == 409
    renamed = client.put(f"/exercises/{eid}", json=face_pull | {"name": "Rope pull"}, headers=auth)
    assert renamed.json()["name"] == "Rope pull"
    for key in ("high_bar_squat", "flat_db_press"):  # an alternative, and a ladder stage
        url = f"/exercises/{exercise_id(client, auth, key)}"
        assert client.delete(url, headers=auth).status_code == 409


def test_loadable_needs_an_increment(client: TestClient, auth: dict[str, str]) -> None:
    body = CURL | {"tracking": "bodyweight_reps", "loadable": True, "increment": 0}
    response = client.post("/exercises", json=body, headers=auth)
    assert response.status_code == 409 and "increment" in response.json()["detail"]


def test_preview_names_every_edit(
    client: TestClient, auth: dict[str, str], plan: str, training_v2: Any
) -> None:
    def details(package: Any) -> dict[str, list[str]]:
        report = client.post("/packages/validate", json=package, headers=auth).json()
        assert report["valid"], report["errors"]
        changes = report["preview"]["changes"]
        return {c["key"]: c["details"] for c in changes if c["action"] != "unchanged"}

    saved = client.get(f"/programs/{plan}/package", headers=auth).json()
    assert details(saved) == {}
    assert details(training_v2) == {}  # items without explicit ids are the same items

    saved["weeks"] = 20
    saved["rules"]["target_rir"] = 1
    items = saved["workouts"][0]["items"]
    items[1]["sets"] = 4
    items[1]["reps"] = [10, 12]
    removed = items.pop()
    items[2], items[3] = items[3], items[2]
    saved["ladders"][0]["stages"][1]["earliest_week"] = 5
    found = details(saved)
    assert found.pop("strength_2027") == ["weeks: 19 -> 20", "reps in reserve: 2 -> 1"]
    assert found.pop("gym_a") == [
        "Chest-supported row, sets: 3 -> 4",
        "Chest-supported row, reps: 8-12 -> 10-12",
        "order of exercises changed",
    ]
    assert found.pop(saved["ladders"][0]["id"]) == ["stage 2, from week: 4 -> 5"]
    assert list(found) == [f"gym_a.{removed['id']}"]


def test_empty_plan_is_explained_in_plain_words(
    client: TestClient, auth: dict[str, str], training_v2: Any
) -> None:
    training_v2["name"] = ""
    training_v2["workouts"][0]["items"] = []
    report = client.post("/packages/validate", json=training_v2, headers=auth).json()
    assert [(e["path"], e["message"], e["fix"]) for e in report["errors"]] == [
        ("name", "This is empty.", "Fill it in."),
        ("workouts[0].items", "This list is empty.", "Add at least 1."),
    ]
