"""What an AI reads and writes, in the ids that plan packages use (gym_a, main_press, ...).

Shared by the MCP server and by the copy-and-paste way of working, so both follow one set of rules.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from difflib import get_close_matches
from typing import Any

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.ai_schemas import AiTargets, AiTargetsCheck, TargetChange
from app.api.meal_schemas import ShoppingItemPut
from app.api.workout_schemas import ExerciseBrief, SetOut, TargetOut, TemplateBrief
from app.domain.shopping import same_name
from app.models import (
    Exercise,
    MealPlan,
    Note,
    Program,
    SetLog,
    ShoppingItem,
    User,
    WorkoutSession,
    WorkoutTemplate,
)
from app.models.enums import (
    NoteSource,
    SessionStatus,
    SetType,
    TargetSource,
    TargetStatus,
    Tracking,
)
from app.packages.common import IssueModel, format_path
from app.packages.training import TrainingRules
from app.services import pains
from app.services import targets as targets_svc
from app.services import workouts as svc
from app.services.common import ConflictError, NotFoundError, local_date
from app.services.meals import put_item

Json = dict[str, Any]


def _some(**values: Any) -> Json:
    """Leave out what is not set, to keep answers short."""
    return {k: v for k, v in values.items() if v is not None and v != [] and v != {}}


def _set(s: SetLog | SetOut) -> Json:
    return _some(
        weight=None if s.weight is None else float(s.weight),
        reps=s.reps,
        seconds=s.seconds,
        rir=s.rir,
    )


# --- Reading ----------------------------------------------------------------------------------


def active_program(db: Session, user: User) -> Program:
    program = svc.active_program(db, user.id)
    if program is None:
        raise ConflictError("There is no active training plan.")
    return program


def program_state(db: Session, user: User, program: Program, now: datetime) -> Json:
    brief = svc.program_brief(program, local_date(user, now))
    return {
        "id": program.key,
        "name": program.name,
        "units": brief.units,
        "today": local_date(user, now).isoformat(),
        "week": brief.week,
        "weeks": brief.weeks,
        "started": brief.started,
        "is_deload_week": brief.is_deload,
        "ladder_stages": {ladder.key: ladder.current_stage for ladder in program.ladders},
    }


def latest_session(db: Session, user: User) -> WorkoutSession:
    session = db.scalar(
        select(WorkoutSession)
        .where(WorkoutSession.user_id == user.id, WorkoutSession.status == SessionStatus.completed)
        .order_by(WorkoutSession.started_at.desc())
        .limit(1)
    )
    if session is None:
        raise ConflictError("No workout has been completed yet.")
    return session


def _performances(
    db: Session,
    user: User,
    exercise_id: uuid.UUID,
    limit: int,
    before: datetime | None = None,
) -> list[Json]:
    """Completed sessions with this exercise, newest first."""
    query = select(WorkoutSession).where(
        WorkoutSession.user_id == user.id,
        WorkoutSession.status == SessionStatus.completed,
        WorkoutSession.id.in_(
            select(SetLog.session_id).where(
                SetLog.exercise_id == exercise_id, SetLog.set_type == SetType.working
            )
        ),
    )
    if before is not None:
        query = query.where(WorkoutSession.started_at < before)
    sessions = db.scalars(query.order_by(WorkoutSession.started_at.desc()).limit(limit)).all()
    logs: dict[uuid.UUID, list[Json]] = {s.id: [] for s in sessions}
    for log in db.scalars(
        select(SetLog)
        .where(
            SetLog.session_id.in_(logs),
            SetLog.exercise_id == exercise_id,
            SetLog.set_type == SetType.working,
        )
        .order_by(SetLog.set_number, SetLog.performed_at)
    ):
        logs[log.session_id].append(_set(log))
    return [
        {
            "session_id": str(s.id),
            "date": local_date(user, s.started_at).isoformat(),
            "week": s.program_week,
            "workout": s.template_name,
            "sets": logs[s.id],
        }
        for s in sessions
    ]


def session_view(db: Session, user: User, session: WorkoutSession) -> Json:
    """One workout: what was done, how it felt, and each exercise's three times before."""
    db.refresh(session, ["sets", "report", "notes"])
    template = db.get(WorkoutTemplate, session.template_id) if session.template_id else None
    item_keys = {i.id: i.key for i in template.items} if template else {}
    groups: dict[tuple[uuid.UUID | None, uuid.UUID], list[SetLog]] = {}
    for s in session.sets:
        if s.set_type == SetType.working:
            groups.setdefault((s.template_item_id, s.exercise_id), []).append(s)
    minutes = None
    if session.ended_at is not None:
        minutes = round((session.ended_at - session.started_at).total_seconds() / 60)
    report = session.report
    return _some(
        session_id=str(session.id),
        workout=template.key if template else None,
        name=session.template_name,
        date=local_date(user, session.started_at).isoformat(),
        week=session.program_week,
        status=session.status.value,
        minutes=minutes,
        exercises=[
            _some(
                item=item_keys.get(item_id) if item_id else None,
                exercise=sets[0].exercise.key,
                name=sets[0].exercise.name,
                muscle_group=sets[0].exercise.muscle_group,
                sets=[_set(s) for s in sorted(sets, key=lambda s: s.set_number)],
                before=[
                    {"date": p["date"], "week": p["week"], "sets": p["sets"]}
                    for p in _performances(db, user, exercise_id, 3, session.started_at)
                ],
            )
            for (item_id, exercise_id), sets in groups.items()
        ],
        report=_some(
            pain=report.pain,
            effort=report.effort,
            energy=report.energy,
            sleep=report.sleep,
            soreness=report.soreness,
            note=report.note,
            pain_next_day=report.pain_next_day,
        )
        if report
        else None,
        notes=[{"from": n.source.value, "text": n.body} for n in session.notes],
    )


def list_sessions(db: Session, user: User, limit: int) -> list[Json]:
    sessions = db.scalars(
        select(WorkoutSession)
        .where(WorkoutSession.user_id == user.id, WorkoutSession.status == SessionStatus.completed)
        .order_by(WorkoutSession.started_at.desc())
        .limit(limit)
    ).all()
    counts = svc.session_set_counts(db, [s.id for s in sessions])
    return [
        {
            "session_id": str(s.id),
            "date": local_date(user, s.started_at).isoformat(),
            "week": s.program_week,
            "workout": s.template_name,
            "sets": counts.get(s.id, 0),
        }
        for s in sessions
    ]


def _library(db: Session, user: User) -> dict[str, Exercise]:
    return {
        e.key: e
        for e in db.scalars(
            select(Exercise)
            .where(Exercise.user_id == user.id, Exercise.archived_at.is_(None))
            .order_by(Exercise.muscle_group, Exercise.name)
        )
    }


def exercise_history(db: Session, user: User, exercise: str, limit: int) -> Json:
    found = db.scalar(select(Exercise).where(Exercise.user_id == user.id, Exercise.key == exercise))
    if found is None:
        found = db.scalar(
            select(Exercise)
            .where(Exercise.user_id == user.id, func.lower(Exercise.name) == exercise.lower())
            .limit(1)
        )
    if found is None:
        known = list(db.scalars(select(Exercise.key).where(Exercise.user_id == user.id)))
        raise ConflictError(f"No exercise {exercise!r}. {_one_of(exercise, known)}")
    return {
        "exercise": found.key,
        "name": found.name,
        "tracking": found.tracking.value,
        "sessions": _performances(db, user, found.id, limit),
    }


def next_time(db: Session, user: User, template_id: uuid.UUID, now: datetime) -> Json:
    """The targets of a workout's next time, with what they are based on."""
    plan = svc.workout_plan(db, user, template_id, now)

    def target(t: TargetOut | None, exercise: ExerciseBrief) -> Json | None:
        if t is None:
            return None
        return _some(
            exercise=exercise.key,
            weight=t.weight,
            sets=t.sets,
            reps=t.reps,
            seconds=t.seconds,
            source=t.source.value,
            status=t.status.value,
            reason=t.reason,
        )

    items = []
    for i in plan.items:
        ladder = i.ladder
        items.append(
            _some(
                item=i.key,
                exercise=i.exercise.key,
                name=i.exercise.name,
                muscle_group=i.exercise.muscle_group,
                tracking=i.exercise.tracking.value,
                increment=i.exercise.increment or None,
                loadable=i.exercise.loadable or None,
                plan=_some(
                    sets=i.planned_sets,
                    reps=[i.rep_min, i.rep_max] if i.rep_min is not None else None,
                    seconds=i.seconds,
                    rest_seconds=i.rest_seconds,
                    rir=i.target_rir,
                    per_side=i.per_side or None,
                    note=i.note,
                ),
                target=target(i.target, i.swap.exercise if i.swap else i.exercise),
                your_suggestion=target(i.suggestion, i.suggestion.exercise)
                if i.suggestion
                else None,
                last_time=_some(
                    date=i.last_time.date.isoformat(), sets=[_set(s) for s in i.last_time.sets]
                )
                if i.last_time
                else None,
                alternatives=[e.key for e in i.alternatives],
                ladder=_some(
                    id=ladder.key,
                    current_stage=ladder.current_stage,
                    stages=[
                        {
                            "stage": s.stage,
                            "exercise": s.exercise.key,
                            "earliest_week": s.earliest_week,
                        }
                        for s in ladder.stages
                    ],
                    suggested_move=_some(stage=ladder.move.stage, reason=ladder.move.reason)
                    if ladder.move
                    else None,
                )
                if ladder
                else None,
            )
        )
    return _some(
        workout=plan.template.key, name=plan.template.name, pain_hold=plan.pain_hold, items=items
    )


def proposed_targets(db: Session, user: User, workout: str | None, now: datetime) -> Json:
    program = active_program(db, user)
    chosen = [_template(program, workout)] if workout else program.templates
    return {
        "program": program_state(db, user, program, now),
        "workouts": [next_time(db, user, t.id, now) for t in chosen],
    }


def pain_log(db: Session, user: User, open_only: bool = False) -> list[Json]:
    """Pains and injuries the user logged: open ones first, then the newest."""
    return [
        _some(
            kind=e.kind.value,
            body_area=e.body_area,
            severity=e.severity,
            started_on=e.started_on.isoformat(),
            healed_on=e.healed_on.isoformat() if e.healed_on else None,
            note=e.note,
        )
        for e in pains.list_entries(db, user)
        if not open_only or e.healed_on is None
    ]


def analysis(db: Session, user: User, session: WorkoutSession, now: datetime) -> Json:
    """One self-contained document, for an AI that cannot reach the app."""
    template = session_template(db, session)
    program = template.program
    rules = TrainingRules.model_validate(program.rules)
    return {
        "program": program_state(db, user, program, now),
        "rules": rules.model_dump(mode="json", exclude_none=True),
        "workout": session_view(db, user, session),
        "pain_log": pain_log(db, user, open_only=True),
        "next_time": next_time(db, user, template.id, now),
        "exercise_library": [
            {"id": e.key, "name": e.name, "muscle_group": e.muscle_group, "tracking": e.tracking}
            for e in _library(db, user).values()
        ],
    }


# --- Targets ----------------------------------------------------------------------------------


def _one_of(value: str, known: list[str]) -> str:
    close = get_close_matches(value, known, n=1)
    hint = f"Did you mean {close[0]!r}? " if close else ""
    return f"{hint}Use one of: {', '.join(sorted(known)) or '(none)'}."


def _template(program: Program, key: str) -> WorkoutTemplate:
    for template in program.templates:
        if template.key == key:
            return template
    raise ConflictError(f"No workout {key!r}. {_one_of(key, [t.key for t in program.templates])}")


def session_template(db: Session, session: WorkoutSession) -> WorkoutTemplate:
    template = db.get(WorkoutTemplate, session.template_id) if session.template_id else None
    if template is None:
        raise ConflictError("This workout is no longer part of a plan, so it has no next targets.")
    return template


@dataclass
class CheckedTargets:
    check: AiTargetsCheck
    template: WorkoutTemplate | None = None
    state: targets_svc.TargetState | None = None


def check_targets(
    db: Session, user: User, raw: AiTargets | Json, program: Program, now: datetime
) -> CheckedTargets:
    """Compare an AI's targets with the current ones. Every problem is named, with its fix."""
    errors: list[IssueModel] = []

    def problem(path: str, message: str, fix: str | None = None) -> None:
        errors.append(IssueModel(path=path, message=message, fix=fix))

    if isinstance(raw, AiTargets):
        body = raw
    else:
        try:
            body = AiTargets.model_validate(raw)
        except ValidationError as exc:
            for e in exc.errors():
                problem(format_path(e["loc"]), str(e["msg"]).removeprefix("Value error, "))
            return CheckedTargets(AiTargetsCheck(valid=False, errors=errors))

    try:
        found = _template(program, body.workout)
    except ConflictError as exc:
        problem("workout", str(exc))
        return CheckedTargets(AiTargetsCheck(valid=False, errors=errors))

    template = targets_svc.load_template(db, user, found.id)
    state = targets_svc.sync_targets(db, user, template, now)
    items = {i.key: i for i in template.items}
    library = _library(db, user)
    changes: list[TargetChange] = []
    seen: set[str] = set()
    for n, new in enumerate(body.targets):
        path = f"targets[{n}]"
        item = items.get(new.item)
        if item is None:
            problem(f"{path}.item", f"No item {new.item!r}.", _one_of(new.item, list(items)))
            continue
        if new.item in seen:
            problem(f"{path}.item", f"{new.item!r} is listed twice.", "Keep one of them.")
        seen.add(new.item)
        entry = state.items[item.id]
        exercise = entry.exercise
        if new.exercise is not None and new.exercise != exercise.key:
            swap = library.get(new.exercise)
            if swap is None:
                problem(
                    f"{path}.exercise",
                    f"No exercise {new.exercise!r} in the library.",
                    _one_of(new.exercise, list(library)),
                )
                continue
            exercise = swap
        timed = item.seconds is not None
        if (exercise.tracking == Tracking.time) != timed:
            problem(
                f"{path}.exercise",
                f"{exercise.key!r} is not measured in {'seconds' if timed else 'reps'}.",
                "Choose an exercise that is measured the same way.",
            )
        elif (new.seconds is not None) != timed:
            problem(path, f"This item uses {'seconds' if timed else 'reps'}.", "Give that instead.")
        elif (
            new.reps is not None
            and item.rep_min is not None
            and item.rep_max is not None
            and not item.rep_min <= new.reps <= item.rep_max
        ):
            problem(
                f"{path}.reps",
                f"{new.reps} is outside the item's rep range.",
                f"Use {item.rep_min} to {item.rep_max}. At the top of the range, add load "
                "or swap the exercise instead of adding reps.",
            )
        if new.weight and exercise.tracking != Tracking.weight_reps and not exercise.loadable:
            problem(
                f"{path}.weight",
                f"{exercise.key!r} takes no load.",
                "Leave weight out, or swap to a loaded exercise.",
            )
        current = entry.target
        changes.append(
            TargetChange(
                item_id=item.id,
                item=item.key,
                current=TargetOut.model_validate(current) if current else None,
                current_exercise=ExerciseBrief.model_validate(
                    current.exercise if current else entry.exercise
                ),
                new=new,
                new_exercise=ExerciseBrief.model_validate(exercise),
            )
        )
    return CheckedTargets(
        AiTargetsCheck(
            valid=not errors,
            errors=errors,
            template=TemplateBrief.model_validate(template),
            units=program.units.value,
            changes=changes,
            note=body.note,
        ),
        template,
        state,
    )


def store_suggestions(db: Session, user: User, checked: CheckedTargets) -> list[uuid.UUID]:
    """Keep checked targets as suggestions, next to the current ones. Replaces earlier ones."""
    assert checked.check.valid and checked.template is not None and checked.state is not None
    items = {i.id: i for i in checked.template.items}
    ids = []
    for change in checked.check.changes:
        entry = checked.state.items[change.item_id]
        if entry.suggestion is not None:
            entry.suggestion.is_pending = False
            db.flush()
        is_swap = change.new_exercise.id != entry.exercise.id
        basis = entry.history[0].session_id if entry.history else None
        new = change.new
        weight = None if new.weight is None else Decimal(str(new.weight)).quantize(Decimal("0.01"))
        exercise = db.get_one(Exercise, change.new_exercise.id)
        target = targets_svc.add_target(
            db,
            user,
            items[change.item_id],
            exercise,
            entry.last_session if is_swap else basis,
            weight=weight,
            sets=new.sets,
            reps=new.reps,
            seconds=new.seconds,
            reason=new.reason,
            source=TargetSource.ai,
            status=TargetStatus.proposed,
            is_active=False,
            is_pending=True,
            is_swap=is_swap,
        )
        ids.append(target.id)
    return ids


# --- Notes and the shopping list --------------------------------------------------------------


def add_note(db: Session, user: User, session: WorkoutSession, text: str) -> Note:
    note = Note(user_id=user.id, session_id=session.id, source=NoteSource.ai, body=text.strip())
    db.add(note)
    db.flush()
    return note


def _find_item(plan: MealPlan, name: str, unit: str | None) -> ShoppingItem | None:
    named = [i for i in plan.shopping_items if same_name(i.name) == same_name(name)]
    if unit is not None:
        exact = [i for i in named if same_name(i.unit or "") == same_name(unit)]
        return exact[0] if exact else (named[0] if len(named) == 1 else None)
    if len(named) > 1:
        units = ", ".join(i.unit or "(no unit)" for i in named)
        raise ConflictError(f"{name!r} is on the list more than once. Give its unit: {units}.")
    return named[0] if named else None


def change_shopping_item(db: Session, user: User, plan: MealPlan, change: Json) -> str:
    """Add an item, or change only the given fields of the one with this name."""
    item = _find_item(plan, change["name"], change.get("unit"))
    if item is None:
        put_item(db, user, plan, uuid.uuid4(), ShoppingItemPut.model_validate(change))
        return "added"
    fields = ("name", "amount", "unit", "section", "note", "pantry", "checked")
    before = {f: getattr(item, f) for f in fields} | {
        "amount": None if item.amount is None else float(item.amount)
    }
    put_item(db, user, plan, item.id, ShoppingItemPut.model_validate(before | change))
    return "changed"


def remove_shopping_item(plan: MealPlan, name: str, unit: str | None) -> None:
    item = _find_item(plan, name, unit)
    if item is None:
        raise NotFoundError(f"shopping item {name!r}")
    plan.shopping_items.remove(item)
