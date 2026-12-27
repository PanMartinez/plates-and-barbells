"""Import and export: round trips, re-imports, matching, and history that is never deleted."""

import copy
import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.exporters.plan_package import build_meal_package, build_training_package
from app.importers import ImportRejectedError, apply_import, prepare_import
from app.models import (
    Exercise,
    Ladder,
    MealPlan,
    MenuEntry,
    Program,
    Recipe,
    SetLog,
    ShoppingItem,
    Target,
    TemplateItem,
    WorkoutSession,
    WorkoutTemplate,
)
from app.models.enums import SessionStatus, ShoppingItemSource, TargetSource
from app.packages.validation import validate_package


def count(db: Session, model: type) -> int:
    return db.scalar(select(func.count()).select_from(model)) or 0


def do_import(db: Session, user_id: Any, raw: Any, **kwargs: Any) -> Any:
    _, target_id = apply_import(db, user_id, raw, **kwargs)
    db.flush()
    db.expire_all()
    return target_id


def item(db: Session, template_key: str, item_key: str) -> TemplateItem:
    return db.scalars(
        select(TemplateItem)
        .join(WorkoutTemplate)
        .where(WorkoutTemplate.key == template_key, TemplateItem.key == item_key)
    ).one()


def log_session(db: Session, user_id: Any, template_key: str, item_key: str) -> WorkoutSession:
    template = db.scalars(select(WorkoutTemplate).where(WorkoutTemplate.key == template_key)).one()
    slot = item(db, template_key, item_key)
    now = datetime(2027, 1, 4, 17, 0, tzinfo=UTC)
    session = WorkoutSession(
        user_id=user_id,
        program_id=template.program_id,
        template_id=template.id,
        template_name=template.name,
        program_week=1,
        started_at=now,
        ended_at=now,
        status=SessionStatus.completed,
    )
    db.add(session)
    db.flush()
    db.add(
        SetLog(
            user_id=user_id,
            session_id=session.id,
            template_item_id=slot.id,
            exercise_id=slot.exercise_id,
            set_number=1,
            weight=Decimal(20),
            reps=10,
            rir=2,
            performed_at=now,
        )
    )
    db.flush()
    return session


# --- Training ---------------------------------------------------------------------------------


def test_training_import_creates_the_plan(db: Session, user: Any, training_v2: Any) -> None:
    program_id = do_import(db, user.id, training_v2)
    program = db.get(Program, program_id)
    assert program.key == "strength_2027"
    assert program.is_active
    assert program.rules["pain_hold"] is None
    assert count(db, Exercise) == 28
    assert [t.key for t in program.templates] == ["gym_a", "gym_b", "gym_c"]
    gym_a = program.templates[0]
    assert gym_a.items[0].ladder.key == "main_press"
    assert [s.exercise.key for s in gym_a.items[0].ladder.stages] == [
        "push_up",
        "incline_db_press_neutral",
        "flat_db_press",
        "barbell_bench_press",
    ]
    squat = item(db, "gym_b", "goblet_squat")
    assert [a.exercise.key for a in squat.alternatives] == ["high_bar_squat"]
    plank = item(db, "gym_c", "side_plank")
    assert (plank.seconds, plank.rep_min, plank.per_side) == (30, None, True)


@pytest.mark.parametrize("fixture", ["training_v2", "training_v1"])
def test_training_round_trip(
    db: Session, user: Any, training_v2: Any, fixture: str, request: pytest.FixtureRequest
) -> None:
    raw = request.getfixturevalue(fixture)
    program_id = do_import(db, user.id, raw)
    exported = build_training_package(db, user.id, program_id)
    expected = validate_package(raw).package
    assert exported.model_dump(exclude={"id"}) == expected.model_dump(exclude={"id"})
    # The exported JSON imports again, unchanged.
    again = json.loads(exported.model_dump_json(exclude_none=True))
    assert validate_package(again).valid


def test_rest_is_set_per_item(db: Session, user: Any, training_v2: Any) -> None:
    items = training_v2["workouts"][0]["items"]
    items[0]["rest_seconds"] = 200
    del items[1]["rest_seconds"]  # older packages do not have it
    do_import(db, user.id, training_v2)
    assert item(db, "gym_a", "main_press").rest_seconds == 200
    assert item(db, "gym_a", "chest_supported_row").rest_seconds == 120
    items[0]["rest_seconds"] = 90
    changes = prepare_import(db, user.id, training_v2).preview.changes
    [workout] = [c for c in changes if c.entity == "workout" and c.action == "update"]
    assert workout.details == ["Pressing ladder, rest, s: 200 -> 90"]
    items[0]["rest_seconds"] = 901
    assert [e.path for e in validate_package(training_v2).errors] == [
        "workouts[0].items[0].rest_seconds"
    ]


def test_reimport_is_idempotent(db: Session, user: Any, training_v2: Any) -> None:
    do_import(db, user.id, training_v2)
    before = {m: count(db, m) for m in (Exercise, Program, WorkoutTemplate, TemplateItem)}
    prepared = prepare_import(db, user.id, training_v2)
    changes = prepared.preview.changes
    assert prepared.preview.action == "update"
    assert {c.action for c in changes if c.entity == "exercise"} == {"unchanged"}
    do_import(db, user.id, training_v2)
    assert {m: count(db, m) for m in before} == before


def test_preview_changes_nothing(db: Session, user: Any, training_v2: Any) -> None:
    prepared = prepare_import(db, user.id, training_v2)
    assert prepared.preview.action == "create"
    assert prepared.preview.summary()["exercise"] == {"create": 28}
    assert count(db, Program) == 0 and count(db, Exercise) == 0


def test_invalid_package_is_rejected_without_changes(
    db: Session, user: Any, training_v2: Any
) -> None:
    training_v2["workouts"][0]["items"][0]["ladder"] = "nope"
    with pytest.raises(ImportRejectedError) as exc:
        apply_import(db, user.id, training_v2)
    assert exc.value.outcome.errors[0].path == "workouts[0].items[0].ladder"
    assert count(db, Program) == 0


def test_reimport_keeps_targets_ladder_stage_and_history(
    db: Session, user: Any, training_v2: Any
) -> None:
    do_import(db, user.id, training_v2)
    row = item(db, "gym_a", "chest_supported_row")
    db.add(
        Target(
            user_id=user.id,
            template_item_id=row.id,
            exercise_id=row.exercise_id,
            weight=Decimal(40),
            sets=3,
            reps=9,
            source=TargetSource.rules,
            reason="x",
        )
    )
    ladder = db.scalars(select(Ladder)).one()
    ladder.current_stage = 2
    log_session(db, user.id, "gym_a", "chest_supported_row")

    changed = copy.deepcopy(training_v2)
    changed["workouts"][0]["items"][1]["sets"] = 4
    do_import(db, user.id, changed)

    assert item(db, "gym_a", "chest_supported_row").sets == 4
    assert count(db, Target) == 1
    assert db.scalars(select(Ladder)).one().current_stage == 2
    assert count(db, SetLog) == 1


def test_removing_a_workout_keeps_sessions_and_sets(
    db: Session, user: Any, training_v2: Any
) -> None:
    do_import(db, user.id, training_v2)
    session = log_session(db, user.id, "gym_c", "biceps_curl")
    session_id = session.id

    without_c = copy.deepcopy(training_v2)
    without_c["workouts"] = without_c["workouts"][:2]
    preview = prepare_import(db, user.id, without_c).preview
    assert any(
        c.entity == "workout" and c.action == "delete" and c.key == "gym_c" for c in preview.changes
    )
    do_import(db, user.id, without_c)

    kept = db.get(WorkoutSession, session_id)
    assert kept.template_id is None
    assert kept.template_name == "Gym C: definition work"
    [set_log] = db.scalars(select(SetLog)).all()
    assert set_log.template_item_id is None
    assert set_log.exercise.key == "biceps_curl"
    # The exercise stays in the library even though no workout uses it now.
    assert db.scalar(select(Exercise).where(Exercise.key == "biceps_curl")) is not None


def test_removing_an_item_drops_its_target_but_not_sets(
    db: Session, user: Any, training_v2: Any
) -> None:
    do_import(db, user.id, training_v2)
    face_pull = item(db, "gym_a", "face_pull")
    db.add(
        Target(
            user_id=user.id,
            template_item_id=face_pull.id,
            exercise_id=face_pull.exercise_id,
            sets=2,
            reps=15,
            source=TargetSource.rules,
        )
    )
    log_session(db, user.id, "gym_a", "face_pull")
    del training_v2["workouts"][0]["items"][5]
    do_import(db, user.id, training_v2)
    assert count(db, Target) == 0
    assert count(db, SetLog) == 1


def test_swapping_the_exercise_in_a_slot_retires_its_target(
    db: Session, user: Any, training_v2: Any
) -> None:
    do_import(db, user.id, training_v2)
    squat = item(db, "gym_b", "goblet_squat")
    db.add(
        Target(
            user_id=user.id,
            template_item_id=squat.id,
            exercise_id=squat.exercise_id,
            sets=3,
            reps=7,
            source=TargetSource.rules,
        )
    )
    swapped = training_v2["workouts"][1]["items"][0]
    swapped.update(id="goblet_squat", exercise="high_bar_squat", alternatives=["goblet_squat"])
    do_import(db, user.id, training_v2)
    assert db.scalars(select(Target)).one().is_active is False
    assert item(db, "gym_b", "goblet_squat").exercise.key == "high_bar_squat"


def test_ladder_stage_removed_clamps_current_stage(
    db: Session, user: Any, training_v2: Any
) -> None:
    do_import(db, user.id, training_v2)
    db.scalars(select(Ladder)).one().current_stage = 4
    training_v2["ladders"][0]["stages"] = training_v2["ladders"][0]["stages"][:2]
    do_import(db, user.id, training_v2)
    ladder = db.scalars(select(Ladder)).one()
    assert [s.stage for s in ladder.stages] == [1, 2]
    assert ladder.current_stage == 2


def test_exercise_matched_by_name_when_ids_differ(db: Session, user: Any, training_v2: Any) -> None:
    db.add(
        Exercise(
            user_id=user.id,
            key="my_goblet",
            name="goblet SQUAT",
            muscle_group="legs",
            equipment="dumbbell",
            tracking="weight_reps",
            increment=Decimal(2),
        )
    )
    db.flush()
    prepared = prepare_import(db, user.id, training_v2)
    change = next(c for c in prepared.preview.changes if c.key == "my_goblet")
    assert change.matched_by == "name"
    assert any("my_goblet" in c for c in prepared.preview.clashes)
    do_import(db, user.id, training_v2)
    assert item(db, "gym_b", "goblet_squat").exercise.key == "my_goblet"
    assert count(db, Exercise) == 28


def test_exercise_matched_by_id_is_updated(db: Session, user: Any, training_v2: Any) -> None:
    do_import(db, user.id, training_v2)
    training_v2["exercises"][1]["increment"] = 2.5
    preview = prepare_import(db, user.id, training_v2).preview
    change = next(c for c in preview.changes if c.key == "incline_db_press_neutral")
    assert change.action == "update"
    assert change.details == ["increment: 2 -> 2.5"]


def test_copy_mode_creates_a_second_program(db: Session, user: Any, training_v2: Any) -> None:
    first = do_import(db, user.id, training_v2)
    second = do_import(db, user.id, training_v2, mode="copy")
    assert first != second
    copy_program = db.get(Program, second)
    assert copy_program.key == "strength_2027_copy"
    assert copy_program.name.endswith("(copy)")
    assert not copy_program.is_active and db.get(Program, first).is_active
    assert count(db, Exercise) == 28  # the library is shared


def test_activate_switches_the_active_program(db: Session, user: Any, training_v2: Any) -> None:
    first = do_import(db, user.id, training_v2)
    other = copy.deepcopy(training_v2)
    other["id"] = "other_plan"
    preview = prepare_import(db, user.id, other, activate=True).preview
    assert any("stops being the active program" in c for c in preview.clashes)
    second = do_import(db, user.id, other, activate=True)
    assert db.get(Program, second).is_active
    assert not db.get(Program, first).is_active


def test_users_do_not_see_each_others_data(db: Session, user: Any, training_v2: Any) -> None:
    from app.models import User

    other = User(email="someone@example.com", password_hash="x")
    db.add(other)
    db.flush()
    do_import(db, user.id, training_v2)
    preview = prepare_import(db, other.id, training_v2).preview
    assert preview.action == "create"
    assert preview.summary()["exercise"] == {"create": 28}


# --- Meals ------------------------------------------------------------------------------------


def test_meal_import_creates_the_plan(db: Session, user: Any, meal_v2: Any) -> None:
    plan = db.get(MealPlan, do_import(db, user.id, meal_v2))
    assert plan.is_active and plan.target_kcal == Decimal(2650)
    assert count(db, Recipe) == 7
    assert count(db, MenuEntry) == 35
    assert len(plan.shopping_items) == 22
    assert [p.day.value for p in plan.prep_sessions] == ["sun", "wed"]
    assert len(plan.prep_sessions[0].steps) == 7
    bread = db.scalars(select(Recipe).where(Recipe.key == "shake_pb_bread_apple")).one()
    assert bread.ingredients[1].unit == "slice"


@pytest.mark.parametrize("fixture", ["meal_v2", "meal_v1"])
def test_meal_round_trip(
    db: Session, user: Any, fixture: str, request: pytest.FixtureRequest
) -> None:
    raw = request.getfixturevalue(fixture)
    plan_id = do_import(db, user.id, raw)
    exported = build_meal_package(db, user.id, plan_id)
    assert exported.model_dump() == validate_package(raw).package.model_dump()


def test_meal_reimport_keeps_ticks_and_menu_items(db: Session, user: Any, meal_v2: Any) -> None:
    plan_id = do_import(db, user.id, meal_v2)
    plan = db.get(MealPlan, plan_id)
    plan.shopping_items[0].checked = True
    db.add(
        ShoppingItem(
            user_id=user.id,
            meal_plan_id=plan_id,
            name="Walnuts",
            amount=140,
            unit="g",
            position=99,
            source=ShoppingItemSource.menu,
        )
    )
    db.flush()
    do_import(db, user.id, meal_v2)
    plan = db.get(MealPlan, plan_id)
    assert plan.shopping_items[0].checked
    assert len(plan.shopping_items) == 23
    assert plan.shopping_items[-1].source == ShoppingItemSource.menu
    assert count(db, Recipe) == 7 and count(db, MenuEntry) == 35


def test_recipe_change_shows_in_preview(db: Session, user: Any, meal_v2: Any) -> None:
    do_import(db, user.id, meal_v2)
    meal_v2["recipes"][0]["ingredients"][0]["amount"] = 80
    preview = prepare_import(db, user.id, meal_v2).preview
    change = next(c for c in preview.changes if c.key == "skyr_oats")
    assert change.action == "update" and change.details == ["ingredients changed"]
