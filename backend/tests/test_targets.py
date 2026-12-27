"""Targets across real weeks: completing, editing the past, pain, ladders and the user's choices."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.workout_schemas import (
    PainNextDayPut,
    ReportPut,
    SessionPut,
    SetPut,
    StagePut,
    TargetPut,
)
from app.models import Exercise, Ladder, SetLog, Target, TemplateItem, User, WorkoutTemplate
from app.models.enums import SessionStatus, TargetSource, TargetStatus
from app.services import targets as targets_svc
from app.services import workouts as svc

MONDAY = datetime(2027, 1, 4, 17, 0, tzinfo=UTC)


def week(n: int, days: int = 0) -> datetime:
    return MONDAY + timedelta(weeks=n - 1, days=days)


class Gym:
    """Does workouts at chosen moments, through the service layer."""

    def __init__(self, db: Session, user: User) -> None:
        self.db, self.user = db, user

    def template(self, key: str = "gym_a") -> WorkoutTemplate:
        return self.db.scalars(select(WorkoutTemplate).where(WorkoutTemplate.key == key)).one()

    def item(self, key: str) -> TemplateItem:
        return self.db.scalars(select(TemplateItem).where(TemplateItem.key == key)).one()

    def exercise(self, key: str) -> Exercise:
        return self.db.scalars(select(Exercise).where(Exercise.key == key)).one()

    def ladder(self) -> Ladder:
        return self.db.scalars(select(Ladder)).one()

    def do(
        self,
        at: datetime,
        item: str,
        reps: list[int],
        weight: float | None = 60,
        rir: int | None = 2,
        exercise: str | None = None,
        template: str = "gym_a",
        status: SessionStatus = SessionStatus.completed,
    ) -> uuid.UUID:
        session_id = uuid.uuid4()
        template_id = self.template(template).id
        svc.put_session(
            self.db, self.user, session_id, SessionPut(template_id=template_id, started_at=at)
        )
        slot = self.item(item)
        used = self.exercise(exercise) if exercise else targets_svc.current_exercise(slot)
        for n, count in enumerate(reps, 1):
            body = SetPut(
                exercise_id=used.id,
                template_item_id=slot.id,
                set_number=n,
                weight=None if weight is None else D(str(weight)),
                reps=count,
                rir=rir,
                performed_at=at + timedelta(minutes=3 * n),
            )
            svc.put_set(self.db, self.user, session_id, uuid.uuid4(), body)
        end = SessionPut(
            template_id=template_id, started_at=at, ended_at=at + timedelta(hours=1), status=status
        )
        svc.put_session(self.db, self.user, session_id, end)
        return session_id

    def plan(self, at: datetime, template: str = "gym_a") -> Any:
        return svc.workout_plan(self.db, self.user, self.template(template).id, at)

    def target(self, at: datetime, item: str, template: str = "gym_a") -> Any:
        return next(i for i in self.plan(at, template).items if i.key == item).target

    def report(self, session_id: uuid.UUID, pain: int) -> None:
        body = ReportPut(pain=pain, effort=3, energy=3, sleep=3)
        svc.put_report(self.db, self.user, session_id, body)


PAIN_RULE = {
    "applies_to_ladder": "main_press",
    "during_session_above": 3,
    "next_morning_above": 0,
    "hold_weeks": 2,
}


@pytest.fixture
def gym(client: TestClient, auth: dict[str, str], db: Session, user: User, training_v2: Any) -> Gym:
    """The user's plan, with the optional pain rule switched on."""
    training_v2["rules"]["pain_hold"] = PAIN_RULE
    assert client.post("/packages/import", json=training_v2, headers=auth).status_code == 200
    return Gym(db, user)


ROW = "chest_supported_row"


# --- The normal cycle -------------------------------------------------------------------------


def test_a_completed_workout_proposes_the_next_one(gym: Gym) -> None:
    session_id = gym.do(week(1), ROW, [12, 12, 12])
    t = gym.target(week(1, 1), ROW)
    assert (t.weight, t.sets, t.reps) == (62.5, 3, 8)
    assert (t.status, t.source) == (TargetStatus.proposed, TargetSource.rules)
    assert gym.db.get_one(Target, t.id).based_on_session_id == session_id
    # Exercises that were not done still have no target.
    assert gym.target(week(1, 1), "face_pull") is None


def test_reading_again_changes_nothing(gym: Gym) -> None:
    gym.do(week(1), ROW, [12, 12, 12])
    first = gym.target(week(1, 1), ROW)
    assert gym.target(week(2), ROW).id == first.id
    assert gym.db.scalar(select(func.count()).select_from(Target)) == 1


def test_abandoned_and_unfinished_sessions_do_not_count(gym: Gym) -> None:
    gym.do(week(1), ROW, [12, 12, 12], status=SessionStatus.abandoned)
    gym.do(week(1), ROW, [12, 12, 12], status=SessionStatus.in_progress)
    assert gym.target(week(1, 1), ROW) is None


def test_a_missed_week_leaves_the_target_waiting(gym: Gym) -> None:
    gym.do(week(1), ROW, [12, 12, 12])
    first = gym.target(week(1, 1), ROW)
    assert gym.target(week(4), ROW).id == first.id


def test_an_item_skipped_in_a_session_keeps_its_target(gym: Gym) -> None:
    gym.do(week(1), ROW, [12, 12, 12])
    first = gym.target(week(1, 1), ROW)
    gym.do(week(2), "face_pull", [15, 15], weight=10)
    assert gym.target(week(2, 1), ROW).id == first.id


def test_practice_before_the_start_sets_the_baseline(gym: Gym) -> None:
    gym.do(week(0), ROW, [9, 9, 9])
    t = gym.target(week(1), ROW)
    assert (t.weight, t.reps) == (60, 10)


def test_set_overrides_apply_from_their_week(gym: Gym) -> None:
    gym.do(week(12, 3), "goblet_squat", [8, 8, 8], weight=20, template="gym_b")
    assert gym.target(week(12, 4), "goblet_squat", "gym_b").sets == 2


# --- Edge cases from the brief ----------------------------------------------------------------


def test_a_swapped_exercise_does_not_touch_the_planned_one(gym: Gym) -> None:
    gym.do(week(1, 3), "goblet_squat", [8, 8, 8], weight=20, template="gym_b")
    before = gym.target(week(1, 4), "goblet_squat", "gym_b")
    assert before.weight == 22
    gym.do(week(2, 3), "goblet_squat", [3, 3, 3], 80, exercise="high_bar_squat", template="gym_b")
    assert gym.target(week(2, 4), "goblet_squat", "gym_b").id == before.id


def test_editing_a_past_session_updates_the_target(gym: Gym) -> None:
    session_id = gym.do(week(1), ROW, [12, 12, 12])
    accepted = gym.target(week(1, 1), ROW)
    targets_svc.accept_targets(gym.db, gym.user, [accepted.id])
    log = gym.db.scalars(
        select(SetLog).where(SetLog.session_id == session_id, SetLog.set_number == 3)
    ).one()
    log.reps = 9
    gym.db.flush()
    t = gym.target(week(1, 1), ROW)
    assert (t.weight, t.reps, t.status) == (60, 10, TargetStatus.proposed)


def test_deload_week_and_the_week_after(gym: Gym) -> None:
    gym.do(week(5), ROW, [12, 12, 12])
    t = gym.target(week(5, 1), ROW)
    assert (t.weight, t.sets) == (60, 2) and "Deload week 6" in t.reason
    gym.do(week(6), ROW, [12, 12])
    t = gym.target(week(6, 1), ROW)
    assert (t.weight, t.sets) == (62.5, 3)


def test_a_late_workout_lands_in_the_deload(gym: Gym) -> None:
    """Done in week 4, week 5 missed: the accepted increase must not be used in week 6."""
    gym.do(week(4), ROW, [12, 12, 12])
    t = gym.target(week(5), ROW)
    assert t.weight == 62.5
    targets_svc.accept_targets(gym.db, gym.user, [t.id])
    t = gym.target(week(6), ROW)
    assert (t.weight, t.sets, t.status) == (60, 2, TargetStatus.proposed)
    assert gym.target(week(7), ROW).weight == 62.5


# --- Pain and ladders -------------------------------------------------------------------------


def test_pain_holds_the_press_but_not_the_row(gym: Gym) -> None:
    session_id = gym.do(week(1), "main_press", [9, 9, 9], weight=None)
    gym.do(week(1), ROW, [12, 12, 12])
    assert gym.target(week(1, 1), "main_press").reps == 10
    gym.report(session_id, 5)
    plan = gym.plan(week(1, 1))
    assert "pain 5/10" in plan.pain_hold
    assert gym.target(week(1, 1), "main_press").reps == 9
    assert gym.target(week(1, 1), ROW).weight == 62.5
    assert gym.target(week(3), "main_press").reps == 9
    assert gym.target(week(4), "main_press").reps == 10


def test_next_day_pain_from_any_workout_holds_even_without_a_report(gym: Gym) -> None:
    gym.do(week(1), "main_press", [9, 9, 9], weight=None)
    legs = gym.do(week(1, 3), "goblet_squat", [8, 8, 8], template="gym_b")
    svc.put_pain_next_day(gym.db, gym.user, legs, PainNextDayPut(pain=1), week(1, 4))
    assert "the day after" in gym.target(week(1, 4), "main_press").reason


def move(gym: Gym, stage: int, at: datetime, weight: float | None = None) -> None:
    body = StagePut(stage=stage, weight=None if weight is None else D(str(weight)))
    targets_svc.put_stage(gym.db, gym.user, gym.ladder().id, body, at)


def press(gym: Gym, at: datetime) -> Any:
    return next(i for i in gym.plan(at).items if i.key == "main_press")


def test_moving_up_the_ladder(gym: Gym) -> None:
    gym.do(week(1), "main_press", [12, 12, 12], weight=None)
    assert press(gym, week(2)).ladder.move is None
    with pytest.raises(svc.ConflictError, match="opens in week 4"):
        move(gym, 2, week(2))
    offer = press(gym, week(4)).ladder.move
    assert offer.stage == 2 and offer.weight is None  # push-ups have no load to halve
    assert press(gym, week(4)).exercise.key == "push_up"  # nothing moves by itself
    move(gym, 2, week(4), weight=16)
    after = press(gym, week(4))
    assert after.exercise.key == "incline_db_press_neutral"
    assert (after.target.weight, after.target.reps, after.target.source) == (16, 8, "user")
    # The first session there replaces the starting weight with a proposal.
    gym.do(week(4), "main_press", [12, 12, 12], weight=16)
    after = press(gym, week(4, 1))
    assert (after.target.weight, after.target.source) == (18, "rules")


def test_a_move_suggests_half_the_previous_weight(gym: Gym) -> None:
    move(gym, 2, week(4))
    assert press(gym, week(4)).target is None  # no weight given: the first entry is the baseline
    gym.do(week(7), "main_press", [10, 10, 10], weight=22)
    assert press(gym, week(9)).ladder.move.weight == 10


def test_pain_offers_a_step_back_once(gym: Gym) -> None:
    gym.do(week(3), "main_press", [10, 10, 10], weight=None)
    move(gym, 2, week(4), weight=16)
    session_id = gym.do(week(4), "main_press", [10, 10, 10], weight=16)
    gym.report(session_id, 6)
    offer = press(gym, week(4, 1)).ladder.move
    assert offer.stage == 1 and "Step back" in offer.reason
    move(gym, 1, week(4, 1))
    after = press(gym, week(4, 1))
    assert after.exercise.key == "push_up" and after.ladder.move is None
    assert after.target.reps == 10 and after.target.reason.startswith("Held")


# --- The user's decisions ---------------------------------------------------------------------


def test_your_own_target_stands_until_the_next_session(gym: Gym) -> None:
    gym.do(week(1), ROW, [12, 12, 12])
    proposed = gym.target(week(1, 1), ROW)
    item_id = gym.item(ROW).id
    for weight in (65, 70):
        body = TargetPut(weight=D(weight), sets=3, reps=9)
        targets_svc.put_target(gym.db, gym.user, item_id, body, week(1, 1))
    t = gym.target(week(3), ROW)
    assert (t.weight, t.reps, t.status, t.source) == (70, 9, "accepted", "user")
    old = gym.db.get_one(Target, proposed.id)
    assert old.status == TargetStatus.overridden and not old.is_active
    gym.do(week(3), ROW, [10, 10, 10], weight=70)
    t = gym.target(week(3, 1), ROW)
    assert (t.weight, t.reps, t.source, t.status) == (70, 11, "rules", "proposed")


def test_a_target_can_be_set_before_the_first_session(gym: Gym) -> None:
    body = TargetPut(weight=D(40), sets=3, reps=8)
    targets_svc.put_target(gym.db, gym.user, gym.item(ROW).id, body, week(1))
    assert gym.target(week(1), ROW).weight == 40


def test_a_target_must_fit_the_exercise(gym: Gym) -> None:
    with pytest.raises(svc.ConflictError, match="measured in reps"):
        body = TargetPut(sets=3, seconds=30)
        targets_svc.put_target(gym.db, gym.user, gym.item(ROW).id, body, week(1))


def test_accepting_ignores_targets_that_were_replaced(gym: Gym) -> None:
    gym.do(week(1), ROW, [12, 12, 12])
    old = gym.target(week(1, 1), ROW)
    gym.do(week(2), ROW, [8, 8, 8], weight=62.5)
    new = gym.target(week(2, 1), ROW)
    assert targets_svc.accept_targets(gym.db, gym.user, [old.id]) == []
    targets_svc.accept_targets(gym.db, gym.user, [new.id])
    assert gym.target(week(2, 1), ROW).status == TargetStatus.accepted


def test_reimporting_a_changed_plan_updates_the_target(
    gym: Gym, client: TestClient, auth: dict[str, str], training_v2: Any
) -> None:
    gym.do(week(1), ROW, [12, 12, 12])
    assert gym.target(week(1, 1), ROW).weight == 62.5
    training_v2["workouts"][0]["items"][1]["reps"] = [10, 15]
    client.post("/packages/import", json=training_v2, headers=auth)
    gym.db.expire_all()
    t = gym.target(week(1, 1), ROW)
    assert (t.weight, t.reps) == (60, 13)


# --- Today ------------------------------------------------------------------------------------


def test_the_next_day_question(gym: Gym) -> None:
    session_id = gym.do(week(1), ROW, [12, 12, 12])
    assert svc.today_view(gym.db, gym.user, week(1)).pain_check is None
    check = svc.today_view(gym.db, gym.user, week(1, 1)).pain_check
    assert check.session_id == session_id and check.date == MONDAY.date()
    assert check.ladder == "Pressing ladder"
    # Skipping it is an answer too: it is not asked again, and nothing is held.
    svc.put_pain_next_day(gym.db, gym.user, session_id, PainNextDayPut(pain=None), week(1, 1))
    assert svc.today_view(gym.db, gym.user, week(1, 1)).pain_check is None
    assert gym.plan(week(1, 1)).pain_hold is None


@pytest.mark.parametrize("rule", [None, {**PAIN_RULE, "next_morning_above": None}])
def test_no_next_day_question_without_a_rule_that_uses_it(gym: Gym, rule: Any) -> None:
    program = gym.template().program
    program.rules = {**program.rules, "pain_hold": rule}
    gym.do(week(1), ROW, [12, 12, 12])
    assert svc.today_view(gym.db, gym.user, week(1, 1)).pain_check is None


def test_the_plan_says_how_long_to_rest(gym: Gym) -> None:
    rest = {i.key: i.rest_seconds for i in gym.plan(week(1), "gym_b").items}
    assert rest["trap_bar_deadlift"] == 180 and rest["dead_bug"] == 45


def test_today_lists_targets_to_review(gym: Gym) -> None:
    gym.do(week(1), ROW, [12, 12, 12])
    t = gym.target(week(1, 1), ROW)
    (review,) = svc.today_view(gym.db, gym.user, week(1, 1)).reviews
    assert review.template.key == "gym_a" and review.proposed == 1
    targets_svc.accept_targets(gym.db, gym.user, [t.id])
    assert svc.today_view(gym.db, gym.user, week(1, 1)).reviews == []


def test_the_plan_names_the_groups_to_ask_about(gym: Gym) -> None:
    assert gym.plan(week(1)).soreness_groups == []
    gym.do(week(1), ROW, [12, 12, 12])
    assert gym.plan(week(1, 3), "gym_b").soreness_groups == ["back"]


# --- Over HTTP --------------------------------------------------------------------------------


def finish(gym: Gym, client: TestClient, auth: dict[str, str], session_id: uuid.UUID) -> Any:
    body = {
        "template_id": str(gym.template().id),
        "started_at": MONDAY.isoformat(),
        "ended_at": (MONDAY + timedelta(hours=1)).isoformat(),
        "status": "completed",
    }
    return client.put(f"/sessions/{session_id}", json=body, headers=auth)


def test_the_whole_flow_over_http(gym: Gym, client: TestClient, auth: dict[str, str]) -> None:
    session_id = gym.do(MONDAY, ROW, [12, 12, 12], status=SessionStatus.in_progress)
    assert finish(gym, client, auth, session_id).status_code == 200
    target = gym.db.scalars(select(Target).where(Target.is_active)).one()  # written on completion

    report = {"pain": 1, "effort": 4, "energy": 3, "sleep": 2, "soreness": {"legs": "mild"}}
    for _ in range(2):  # a resend changes nothing
        response = client.put(f"/sessions/{session_id}/report", json=report, headers=auth)
        assert response.status_code == 200, response.text
    saved = client.get(f"/sessions/{session_id}", headers=auth).json()["report"]
    assert saved["soreness"] == {"legs": "mild"} and saved["effort"] == 4

    accepted = client.post("/targets/accept", json={"ids": [str(target.id)]}, headers=auth)
    assert accepted.json()[0]["status"] == "accepted"
    own = client.put(
        f"/items/{gym.item(ROW).id}/target",
        json={"weight": 61, "sets": 3, "reps": 8},
        headers=auth,
    )
    assert own.json()["source"] == "user"
    early = client.put(f"/ladders/{gym.ladder().id}/stage", json={"stage": 2}, headers=auth)
    assert early.status_code == 409


@pytest.mark.parametrize(
    ("field", "value"), [("pain", 11), ("effort", 0), ("soreness", {"legs": "awful"})]
)
def test_a_report_is_validated(
    gym: Gym, client: TestClient, auth: dict[str, str], field: str, value: Any
) -> None:
    session_id = gym.do(MONDAY, ROW, [12])
    body = {"pain": 0, "effort": 3, "energy": 3, "sleep": 3} | {field: value}
    assert client.put(f"/sessions/{session_id}/report", json=body, headers=auth).status_code == 422


def test_the_pain_score_is_optional(gym: Gym, client: TestClient, auth: dict[str, str]) -> None:
    session_id = gym.do(MONDAY, ROW, [12])
    body = {"effort": 3, "energy": 3, "sleep": 3}
    response = client.put(f"/sessions/{session_id}/report", json=body, headers=auth)
    assert response.status_code == 200 and response.json()["pain"] is None


def test_a_workout_is_saved_even_if_the_engine_fails(
    gym: Gym, client: TestClient, auth: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    session_id = gym.do(MONDAY, ROW, [12], status=SessionStatus.in_progress)

    def broken(*_: Any) -> None:
        raise RuntimeError("bug")

    monkeypatch.setattr(targets_svc, "sync_targets", broken)
    response = finish(gym, client, auth, session_id)
    assert response.status_code == 200 and response.json()["status"] == "completed"


def test_other_users_data_is_not_found(gym: Gym) -> None:
    session_id = gym.do(MONDAY, ROW, [12])
    stranger = User(email="other@example.com", password_hash="x", timezone="Europe/Warsaw")
    gym.db.add(stranger)
    gym.db.flush()
    with pytest.raises(svc.NotFoundError):
        svc.put_pain_next_day(gym.db, stranger, session_id, PainNextDayPut(pain=1), MONDAY)
    with pytest.raises(svc.NotFoundError):
        body = TargetPut(sets=3, reps=8)
        targets_svc.put_target(gym.db, stranger, gym.item(ROW).id, body, MONDAY)
    with pytest.raises(svc.NotFoundError):
        body = StagePut(stage=2)
        targets_svc.put_stage(gym.db, stranger, gym.ladder().id, body, MONDAY)
