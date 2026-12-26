"""Today, workout plans, and idempotent session and set writes."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Ladder, SetLog, Target, TemplateItem, WorkoutSession, WorkoutTemplate
from app.models.enums import TargetSource
from app.services import workouts as svc

MONDAY = datetime(2027, 1, 4, 17, 0, tzinfo=UTC)


@pytest.fixture
def plan(client: TestClient, auth: dict[str, str], training_v2: Any) -> str:
    return client.post("/packages/import", json=training_v2, headers=auth).json()["id"]


def template_id(db: Session, key: str) -> str:
    return str(db.scalars(select(WorkoutTemplate.id).where(WorkoutTemplate.key == key)).one())


def item_of(db: Session, template_key: str, item_key: str) -> TemplateItem:
    return db.scalars(
        select(TemplateItem)
        .join(WorkoutTemplate)
        .where(WorkoutTemplate.key == template_key, TemplateItem.key == item_key)
    ).one()


def set_body(item: TemplateItem, number: int, **extra: Any) -> dict[str, Any]:
    body = {
        "exercise_id": str(item.exercise_id),
        "template_item_id": str(item.id),
        "set_number": number,
        "weight": 40,
        "reps": 10,
        "rir": 2,
        "performed_at": (MONDAY + timedelta(minutes=number * 3)).isoformat(),
    }
    return body | extra


def start(client: TestClient, auth: dict[str, str], tid: str, **extra: Any) -> str:
    session_id = str(uuid.uuid4())
    body = {"template_id": tid, "started_at": MONDAY.isoformat()} | extra
    response = client.put(f"/sessions/{session_id}", json=body, headers=auth)
    assert response.status_code == 200, response.text
    return session_id


def count(db: Session, model: type) -> int:
    return db.scalar(select(func.count()).select_from(model)) or 0


# --- Today and plans --------------------------------------------------------------------------


def test_today_on_the_first_monday(
    client: TestClient, auth: dict[str, str], db: Session, user: Any, plan: str
) -> None:
    view = svc.today_view(db, user, MONDAY)
    assert view.program.week == 1 and view.program.started
    assert view.suggested.key == "gym_a"
    assert [t.key for t in view.templates] == ["gym_a", "gym_b", "gym_c"]
    assert client.get("/today", headers=auth).status_code == 200


def test_today_without_a_program(client: TestClient, auth: dict[str, str]) -> None:
    body = client.get("/today", headers=auth).json()
    assert body["program"] is None and body["suggested"] is None


def test_today_reports_an_in_progress_session(
    client: TestClient, auth: dict[str, str], db: Session, plan: str
) -> None:
    session_id = start(client, auth, template_id(db, "gym_a"))
    assert client.get("/today", headers=auth).json()["in_progress_session_id"] == session_id


def test_workout_plan_for_gym_a(db: Session, user: Any, plan: str) -> None:
    result = svc.workout_plan(db, user, uuid.UUID(template_id(db, "gym_a")), MONDAY)
    assert result.program.week == 1 and not result.program.is_deload
    assert result.warmup[0] == {"name": "Band pull-aparts", "prescription": "2 x 15"}
    press = result.items[0]
    assert press.ladder.current_stage == 1 and press.exercise.key == "push_up"
    assert [s.available for s in press.ladder.stages] == [True, False, False, False]
    assert (press.rep_min, press.rep_max, press.target_rir) == (8, 12, 2)
    rdl = result.items[4]
    assert rdl.target_rir == 3  # the item overrides the rule
    assert press.target is None and press.last_time is None


def test_workout_plan_in_a_deload_and_override_week(db: Session, user: Any, plan: str) -> None:
    week_18 = MONDAY + timedelta(weeks=17)
    result = svc.workout_plan(db, user, uuid.UUID(template_id(db, "gym_b")), week_18)
    assert result.program.week == 18 and result.program.is_deload
    sets = {i.key: (i.planned_sets, i.sets) for i in result.items}
    assert sets["goblet_squat"] == (3, 1)  # leg override to 2, then deload to 1
    assert sets["one_arm_db_row"] == (3, 2)  # back: deload only


def test_plan_follows_the_ladder_and_ignores_stale_targets(
    db: Session, user: Any, plan: str
) -> None:
    press_item = item_of(db, "gym_a", "main_press")
    push_up_id = db.scalars(select(Ladder)).one().stages[0].exercise_id
    db.add(
        Target(
            user_id=user.id,
            template_item_id=press_item.id,
            exercise_id=push_up_id,
            sets=3,
            reps=10,
            source=TargetSource.rules,
            reason="push-ups",
        )
    )
    db.scalars(select(Ladder)).one().current_stage = 2
    db.flush()
    press = svc.workout_plan(db, user, uuid.UUID(template_id(db, "gym_a")), MONDAY).items[0]
    assert press.exercise.key == "incline_db_press_neutral"
    assert press.target is None  # the target was for push-ups


def test_last_time_shows_the_latest_completed_session(
    client: TestClient, auth: dict[str, str], db: Session, user: Any, plan: str
) -> None:
    tid = template_id(db, "gym_a")
    row = item_of(db, "gym_a", "chest_supported_row")
    first = start(client, auth, tid)
    client.put(
        f"/sessions/{first}/sets/{uuid.uuid4()}", json=set_body(row, 1, weight=40), headers=auth
    )
    client.put(
        f"/sessions/{first}/sets/{uuid.uuid4()}",
        json=set_body(row, 0 + 1, set_type="warmup", weight=20),
        headers=auth,
    )
    client.put(
        f"/sessions/{first}",
        json={
            "template_id": tid,
            "started_at": MONDAY.isoformat(),
            "ended_at": (MONDAY + timedelta(hours=1)).isoformat(),
            "status": "completed",
        },
        headers=auth,
    )
    # An unfinished later session does not count as "last time".
    later = str(uuid.uuid4())
    client.put(
        f"/sessions/{later}",
        json={"template_id": tid, "started_at": (MONDAY + timedelta(days=7)).isoformat()},
        headers=auth,
    )
    client.put(
        f"/sessions/{later}/sets/{uuid.uuid4()}", json=set_body(row, 1, weight=99), headers=auth
    )

    last = svc.workout_plan(db, user, uuid.UUID(tid), MONDAY).items[1].last_time
    assert str(last.session_id) == first
    assert [(s.weight, s.set_type.value) for s in last.sets] == [(40, "working")]
    swap = client.get(f"/exercises/{row.exercise_id}/last", headers=auth).json()
    assert swap["session_id"] == first
    excluded = client.get(
        f"/exercises/{row.exercise_id}/last", params={"exclude_session": first}, headers=auth
    )
    assert excluded.json() is None


# --- Idempotent writes ------------------------------------------------------------------------


def test_replaying_session_and_set_writes_creates_no_duplicates(
    client: TestClient, auth: dict[str, str], db: Session, plan: str
) -> None:
    tid = template_id(db, "gym_a")
    row = item_of(db, "gym_a", "chest_supported_row")
    session_id, set_id = str(uuid.uuid4()), str(uuid.uuid4())
    for _ in range(3):  # the offline queue may send the same writes again
        assert (
            client.put(
                f"/sessions/{session_id}",
                json={"template_id": tid, "started_at": MONDAY.isoformat()},
                headers=auth,
            ).status_code
            == 200
        )
        assert (
            client.put(
                f"/sessions/{session_id}/sets/{set_id}", json=set_body(row, 1), headers=auth
            ).status_code
            == 200
        )
    assert count(db, WorkoutSession) == 1 and count(db, SetLog) == 1


def test_editing_a_set_updates_it(
    client: TestClient, auth: dict[str, str], db: Session, plan: str
) -> None:
    row = item_of(db, "gym_a", "chest_supported_row")
    session_id = start(client, auth, template_id(db, "gym_a"))
    set_id = str(uuid.uuid4())
    client.put(
        f"/sessions/{session_id}/sets/{set_id}", json=set_body(row, 1, rir=None), headers=auth
    )
    edited = client.put(
        f"/sessions/{session_id}/sets/{set_id}", json=set_body(row, 1, reps=11, rir=1), headers=auth
    ).json()
    assert (edited["reps"], edited["rir"]) == (11, 1)
    session = client.get(f"/sessions/{session_id}", headers=auth).json()
    assert len(session["sets"]) == 1


def test_deleting_a_set_is_idempotent(
    client: TestClient, auth: dict[str, str], db: Session, plan: str
) -> None:
    row = item_of(db, "gym_a", "chest_supported_row")
    session_id = start(client, auth, template_id(db, "gym_a"))
    set_id = str(uuid.uuid4())
    client.put(f"/sessions/{session_id}/sets/{set_id}", json=set_body(row, 1), headers=auth)
    for _ in range(2):
        assert (
            client.delete(f"/sessions/{session_id}/sets/{set_id}", headers=auth).status_code == 204
        )
    assert count(db, SetLog) == 0


def test_session_week_comes_from_the_start_time(
    client: TestClient, auth: dict[str, str], db: Session, plan: str
) -> None:
    week_3 = (MONDAY + timedelta(weeks=2)).isoformat()
    session_id = start(client, auth, template_id(db, "gym_a"), started_at=week_3)
    assert client.get(f"/sessions/{session_id}", headers=auth).json()["program_week"] == 3


def test_finish_and_reopen(
    client: TestClient, auth: dict[str, str], db: Session, plan: str
) -> None:
    tid = template_id(db, "gym_a")
    session_id = start(client, auth, tid)
    end = (MONDAY + timedelta(minutes=55)).isoformat()
    done = client.put(
        f"/sessions/{session_id}",
        json={
            "template_id": tid,
            "started_at": MONDAY.isoformat(),
            "ended_at": end,
            "status": "completed",
        },
        headers=auth,
    ).json()
    assert done["status"] == "completed" and done["ended_at"].startswith("2027-01-04T17:55")
    listed = client.get("/sessions", params={"status": "completed"}, headers=auth).json()
    assert [s["id"] for s in listed] == [session_id]


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"started_at": "2027-01-04T17:00:00"}, 422),  # no time zone
        ({"started_at": MONDAY.isoformat(), "ended_at": "2027-01-04T16:00:00Z"}, 422),
    ],
)
def test_bad_session_writes(
    client: TestClient, auth: dict[str, str], plan: str, body: dict[str, Any], status: int
) -> None:
    assert client.put(f"/sessions/{uuid.uuid4()}", json=body, headers=auth).status_code == status


def test_session_cannot_move_to_another_workout(
    client: TestClient, auth: dict[str, str], db: Session, plan: str
) -> None:
    session_id = start(client, auth, template_id(db, "gym_a"))
    moved = client.put(
        f"/sessions/{session_id}",
        json={"template_id": template_id(db, "gym_b"), "started_at": MONDAY.isoformat()},
        headers=auth,
    )
    assert moved.status_code == 409


def test_bad_set_writes(client: TestClient, auth: dict[str, str], db: Session, plan: str) -> None:
    row = item_of(db, "gym_a", "chest_supported_row")
    other_item = item_of(db, "gym_b", "goblet_squat")
    session_id = start(client, auth, template_id(db, "gym_a"))
    url = f"/sessions/{session_id}/sets/{uuid.uuid4()}"
    assert client.put(url, json=set_body(row, 1, reps=None), headers=auth).status_code == 422
    assert client.put(url, json=set_body(row, 1, rir=5), headers=auth).status_code == 422
    assert client.put(url, json=set_body(row, 1, weight=-1), headers=auth).status_code == 422
    wrong_item = set_body(row, 1, template_item_id=str(other_item.id))
    assert client.put(url, json=wrong_item, headers=auth).status_code == 404
    unknown = set_body(row, 1, exercise_id=str(uuid.uuid4()))
    assert client.put(url, json=unknown, headers=auth).status_code == 404
    missing_session = f"/sessions/{uuid.uuid4()}/sets/{uuid.uuid4()}"
    assert client.put(missing_session, json=set_body(row, 1), headers=auth).status_code == 404


def test_a_set_id_cannot_jump_sessions(
    client: TestClient, auth: dict[str, str], db: Session, plan: str
) -> None:
    row = item_of(db, "gym_a", "chest_supported_row")
    first = start(client, auth, template_id(db, "gym_a"))
    second = start(client, auth, template_id(db, "gym_a"))
    set_id = str(uuid.uuid4())
    client.put(f"/sessions/{first}/sets/{set_id}", json=set_body(row, 1), headers=auth)
    assert (
        client.put(
            f"/sessions/{second}/sets/{set_id}", json=set_body(row, 1), headers=auth
        ).status_code
        == 409
    )


def test_swapped_exercise_is_logged_under_the_same_item(
    client: TestClient, auth: dict[str, str], db: Session, plan: str
) -> None:
    squat = item_of(db, "gym_b", "goblet_squat")
    high_bar = squat.alternatives[0].exercise_id
    session_id = start(client, auth, template_id(db, "gym_b"))
    swapped = set_body(squat, 1, exercise_id=str(high_bar), weight=60)
    assert (
        client.put(
            f"/sessions/{session_id}/sets/{uuid.uuid4()}", json=swapped, headers=auth
        ).status_code
        == 200
    )
    stored = db.scalars(select(SetLog)).one()
    assert stored.exercise_id == high_bar and stored.template_item_id == squat.id


def test_sets_survive_a_plan_edit_that_removed_their_slot(
    client: TestClient, auth: dict[str, str], db: Session, plan: str, training_v2: Any
) -> None:
    """The phone was offline while the slot and then the whole workout left the plan."""
    item = item_of(db, "gym_b", "goblet_squat")
    body, gone = set_body(item, 1), template_id(db, "gym_b")
    del training_v2["workouts"][1]
    client.post("/packages/import", json=training_v2, headers=auth)
    session_id = start(client, auth, gone)
    response = client.put(f"/sessions/{session_id}/sets/{uuid.uuid4()}", json=body, headers=auth)
    assert response.status_code == 200 and response.json()["template_item_id"] is None
    saved = client.get(f"/sessions/{session_id}", headers=auth).json()
    assert saved["exercises"][0]["key"] == "goblet_squat"
