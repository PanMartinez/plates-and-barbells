"""Keeps each item's target in step with the log, and applies the user's decisions.

`sync_targets` compares what the engine proposes now with the stored target and replaces it only
when something changed. It runs when a workout is completed and whenever a plan is read, so edits
to past sessions, pain answers, a new week and plan imports are all picked up without extra code.
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import Session, selectinload

from app.api.workout_schemas import StagePut, TargetPut
from app.domain.progression import (
    ExerciseSpec,
    Hold,
    ItemSpec,
    LoggedSet,
    NextStage,
    Occurrence,
    PainReport,
    Performance,
    Proposal,
    active_hold,
    find_holds,
    next_target,
    start_weight,
    suggested_stage,
    working_weight,
)
from app.domain.schedule import (
    calendar_week,
    effective_sets,
    is_deload,
    next_occurrence,
    program_week,
    week_start,
)
from app.models import (
    Exercise,
    Ladder,
    LadderStage,
    Program,
    SessionReport,
    SetLog,
    Target,
    TemplateItem,
    User,
    WorkoutSession,
    WorkoutTemplate,
)
from app.models.enums import SessionStatus, SetType, TargetSource, TargetStatus, Tracking
from app.packages.training import TrainingRules
from app.services.common import ConflictError, NotFoundError, local_date


@dataclass(frozen=True)
class Move:
    stage: LadderStage
    weight: Decimal | None
    reason: str


@dataclass
class ItemState:
    exercise: Exercise
    history: list[Performance]
    target: Target | None = None
    suggestion: Target | None = None
    """An AI's target that waits for the user."""
    move: Move | None = None
    last_session: uuid.UUID | None = None
    """The newest session with this item, whatever exercise was done."""


@dataclass
class TargetState:
    items: dict[uuid.UUID, ItemState]
    week: int
    """The program week the workout is next due in."""
    hold: Hold | None = None


def current_stage(ladder: Ladder) -> LadderStage:
    return next((s for s in ladder.stages if s.stage == ladder.current_stage), ladder.stages[0])


def current_exercise(item: TemplateItem) -> Exercise:
    if item.ladder is not None:
        return current_stage(item.ladder).exercise
    assert item.exercise is not None
    return item.exercise


def load_template(db: Session, user: User, template_id: uuid.UUID) -> WorkoutTemplate:
    items = selectinload(WorkoutTemplate.items)
    template = db.scalar(
        select(WorkoutTemplate)
        .where(WorkoutTemplate.id == template_id, WorkoutTemplate.user_id == user.id)
        .options(
            selectinload(WorkoutTemplate.program)
            .selectinload(Program.ladders)
            .selectinload(Ladder.stages)
            .selectinload(LadderStage.exercise),
            items.selectinload(TemplateItem.exercise),
            items.selectinload(TemplateItem.alternatives),
            items.selectinload(TemplateItem.ladder),
        )
    )
    if template is None:
        raise NotFoundError("workout")
    return template


def _completed_sessions(db: Session, program: Program) -> list[WorkoutSession]:
    return list(
        db.scalars(
            select(WorkoutSession)
            .where(
                WorkoutSession.program_id == program.id,
                WorkoutSession.status == SessionStatus.completed,
            )
            .order_by(WorkoutSession.started_at.desc())
        )
    )


def sync_targets(db: Session, user: User, template: WorkoutTemplate, now: datetime) -> TargetState:
    """Bring the template's targets up to date and return them with their context."""
    # One request at a time per workout: only one active target per item may exist.
    db.execute(
        select(WorkoutTemplate.id).where(WorkoutTemplate.id == template.id).with_for_update()
    )
    program = template.program
    rules = TrainingRules.model_validate(program.rules)
    start = program.start_date
    today = local_date(user, now)

    sessions = {s.id: s for s in _completed_sessions(db, program)}
    days = {s.id: local_date(user, s.started_at) for s in sessions.values()}
    this_week = week_start(start, today)
    done_this_week = any(
        s.template_id == template.id and this_week <= days[s.id] <= today for s in sessions.values()
    )
    due = next_occurrence(start, today, done_this_week)
    due_week = calendar_week(start, due)
    week = program_week(start, due, program.weeks)
    deload = is_deload(rules, week) and due >= start

    holds = _holds(db, program, rules, sessions, days)
    hold = active_hold(holds, due_week)
    held_ladder = None
    if rules.pain_hold is not None:
        key = rules.pain_hold.applies_to_ladder
        held_ladder = next((ladder for ladder in program.ladders if ladder.key == key), None)
    held_exercises = {s.exercise_id for s in held_ladder.stages} if held_ladder else set()

    logs = _logs(db, template, sessions)
    stored: dict[uuid.UUID, Target] = {}
    pending: dict[uuid.UUID, Target] = {}
    for t in db.scalars(
        select(Target)
        .where(
            Target.template_item_id.in_([i.id for i in template.items]),
            or_(Target.is_active, Target.is_pending),
        )
        .options(selectinload(Target.exercise))
        .execution_options(populate_existing=True)
    ):
        (stored if t.is_active else pending)[t.template_item_id] = t
    order = {session_id: n for n, session_id in enumerate(sessions)}  # newest first
    last_done: dict[uuid.UUID, uuid.UUID] = {}
    for (item_id, _), by_session in logs.items():
        candidates = [*by_session, *([last_done[item_id]] if item_id in last_done else [])]
        if candidates:
            last_done[item_id] = min(candidates, key=order.__getitem__)
    names = _alternative_names(db, template)

    state = TargetState(items={}, week=week, hold=hold if held_ladder else None)
    for item in template.items:
        exercise = current_exercise(item)
        in_hold_scope = exercise.id in held_exercises
        history = [
            Performance(
                session_id=session_id,
                week=sessions[session_id].program_week,
                sets=tuple(sets),
                required_sets=effective_sets(
                    rules,
                    sessions[session_id].program_week,
                    item.sets,
                    exercise.muscle_group,
                    exercise.key,
                ),
                is_deload=is_deload(rules, sessions[session_id].program_week)
                and days[session_id] >= start,
                held=in_hold_scope
                and active_hold(
                    holds,
                    calendar_week(start, days[session_id]),
                    before=sessions[session_id].started_at,
                )
                is not None,
            )
            for session_id, sets in logs[item.id, exercise.id].items()
        ]
        item_hold = hold if in_hold_scope else None
        when = Occurrence(week, deload, item_hold.reason if item_hold else None)
        following = None
        if item.ladder is not None:
            after = current_stage(item.ladder).stage + 1
            following = next((s for s in item.ladder.stages if s.stage == after), None)

        proposal = next_target(
            ItemSpec(
                sets=effective_sets(rules, week, item.sets, exercise.muscle_group, exercise.key),
                target_rir=item.target_rir if item.target_rir is not None else rules.target_rir,
                rep_min=item.rep_min,
                rep_max=item.rep_max,
                seconds=item.seconds,
            ),
            ExerciseSpec(exercise.name, exercise.tracking, exercise.increment, exercise.loadable),
            history,
            rules,
            when,
            program.units.value,
            NextStage(following.exercise.name, following.earliest_week) if following else None,
            names[item.id],
        )
        entry = ItemState(exercise, history, last_session=last_done.get(item.id))
        suggestion = pending.get(item.id)
        if suggestion is not None:
            if _still_waiting(suggestion, entry):
                entry.suggestion = suggestion
            else:
                suggestion.is_pending = False
        entry.target = _reconcile(db, user, item, entry, stored.get(item.id), proposal)
        if item.ladder is not None:
            entry.move = _move(item.ladder, item, when, item_hold, history, logs)
        state.items[item.id] = entry
    db.flush()
    return state


def _holds(
    db: Session,
    program: Program,
    rules: TrainingRules,
    sessions: dict[uuid.UUID, WorkoutSession],
    days: dict[uuid.UUID, date],
) -> list[Hold]:
    if rules.pain_hold is None or not sessions:
        return []
    reports = db.scalars(select(SessionReport).where(SessionReport.session_id.in_(sessions)))
    return find_holds(
        rules,
        [
            PainReport(
                at=sessions[r.session_id].started_at,
                calendar_week=calendar_week(program.start_date, days[r.session_id]),
                pain=r.pain,
                pain_next_day=r.pain_next_day,
            )
            for r in reports
        ],
    )


Logs = dict[tuple[uuid.UUID, uuid.UUID], dict[uuid.UUID, list[LoggedSet]]]


def _logs(
    db: Session, template: WorkoutTemplate, sessions: dict[uuid.UUID, WorkoutSession]
) -> Logs:
    """Working sets by (item, exercise), then by session, newest session first."""
    by_session: dict[uuid.UUID, list[SetLog]] = defaultdict(list)
    for log in db.scalars(
        select(SetLog)
        .where(
            SetLog.template_item_id.in_([i.id for i in template.items]),
            SetLog.set_type == SetType.working,
        )
        .order_by(SetLog.set_number, SetLog.performed_at)
    ):
        by_session[log.session_id].append(log)
    logs: Logs = defaultdict(dict)
    for session_id in sessions:  # already newest first
        for log in by_session.get(session_id, []):
            assert log.template_item_id is not None
            logs[log.template_item_id, log.exercise_id].setdefault(session_id, []).append(
                LoggedSet(log.weight, log.reps, log.seconds, log.rir)
            )
    return logs


def _alternative_names(db: Session, template: WorkoutTemplate) -> dict[uuid.UUID, list[str]]:
    ids = {a.exercise_id for i in template.items for a in i.alternatives}
    names = dict(db.execute(select(Exercise.id, Exercise.name).where(Exercise.id.in_(ids))).all())
    return {i.id: [names[a.exercise_id] for a in i.alternatives] for i in template.items}


def _reconcile(
    db: Session,
    user: User,
    item: TemplateItem,
    state: ItemState,
    stored: Target | None,
    proposal: Proposal | None,
) -> Target | None:
    """Keep the stored target if it still holds, else replace it with a new proposal."""
    exercise = state.exercise
    basis = state.history[0].session_id if state.history else None
    if stored is not None and _still_waiting(stored, state):
        # The user's (or an accepted AI's) target stands until the exercise is next done.
        if stored.source != TargetSource.rules:
            return stored
        if proposal is not None and (stored.weight, stored.sets, stored.reps, stored.seconds) == (
            proposal.weight,
            proposal.sets,
            proposal.reps,
            proposal.seconds,
        ):
            if stored.reason != proposal.reason:
                stored.reason = proposal.reason
            return stored
    if stored is not None:
        stored.is_active = False
        db.flush()
    if proposal is None:
        return None
    return add_target(
        db,
        user,
        item,
        exercise,
        basis,
        weight=proposal.weight,
        sets=proposal.sets,
        reps=proposal.reps,
        seconds=proposal.seconds,
        reason=proposal.reason,
        source=TargetSource.rules,
        status=TargetStatus.proposed,
    )


def _still_waiting(target: Target, state: ItemState) -> bool:
    """True until the target's exercise is next done, or for a swap the item itself."""
    if target.is_swap:
        return target.based_on_session_id == state.last_session
    basis = state.history[0].session_id if state.history else None
    return target.exercise_id == state.exercise.id and target.based_on_session_id == basis


def add_target(
    db: Session,
    user: User,
    item: TemplateItem,
    exercise: Exercise,
    basis: uuid.UUID | None,
    **values: object,
) -> Target:
    target = Target(
        user_id=user.id,
        template_item_id=item.id,
        exercise_id=exercise.id,
        based_on_session_id=basis,
        **values,
    )
    db.add(target)
    db.flush()
    return target


def _move(
    ladder: Ladder,
    item: TemplateItem,
    when: Occurrence,
    hold: Hold | None,
    history: list[Performance],
    logs: Logs,
) -> Move | None:
    here = current_stage(ladder)
    number = suggested_stage(
        here.stage,
        {s.stage: s.earliest_week for s in ladder.stages},
        when,
        hold,
        ladder.stage_since,
    )
    if number is None:
        return None
    stage = next(s for s in ladder.stages if s.stage == number)
    weight = None
    if stage.exercise.tracking == Tracking.weight_reps or stage.exercise.loadable:
        earlier = next(iter(logs[item.id, stage.exercise_id].values()), None)
        if earlier is not None:
            weight = working_weight(earlier)
        elif history:
            weight = start_weight(working_weight(history[0].sets), stage.exercise.increment)
    if hold is not None:
        reason = f"Step back one stage: {hold.reason}"
    else:
        reason = f"Open since week {stage.earliest_week}. Move when this stage is pain-free."
    return Move(stage, weight, reason)


# --- The user's decisions ---------------------------------------------------------------------


def accept_targets(db: Session, user: User, ids: list[uuid.UUID]) -> list[Target]:
    """Accept the targets the user saw. One that was replaced since then is left alone.

    An accepted suggestion takes the place of the item's current target.
    """
    targets = _open_targets(db, user, ids)
    for suggestion in (t for t in targets if t.is_pending):
        current = db.scalar(
            select(Target).where(
                Target.template_item_id == suggestion.template_item_id, Target.is_active
            )
        )
        if current is not None:
            current.is_active = False
            current.status = TargetStatus.overridden
            db.flush()
        suggestion.is_pending = False
        suggestion.is_active = True
        db.flush()
    targets = [t for t in targets if t.is_active]
    for target in targets:
        target.status = TargetStatus.accepted
    db.flush()
    return targets


def dismiss_targets(db: Session, user: User, ids: list[uuid.UUID]) -> None:
    """Drop suggestions, or the user's own targets. The rules then propose again."""
    for target in _open_targets(db, user, ids):
        target.is_active = target.is_pending = False
        target.status = TargetStatus.overridden
    db.flush()


def _open_targets(db: Session, user: User, ids: list[uuid.UUID]) -> list[Target]:
    # Locked in the order sync_targets uses, so a sync cannot replace them halfway.
    templates = (
        select(TemplateItem.template_id)
        .join(Target, Target.template_item_id == TemplateItem.id)
        .where(Target.id.in_(ids), Target.user_id == user.id)
    )
    db.execute(
        select(WorkoutTemplate.id)
        .where(WorkoutTemplate.id.in_(templates))
        .order_by(WorkoutTemplate.id)
        .with_for_update()
    )
    return list(
        db.scalars(
            select(Target)
            .where(
                Target.id.in_(ids),
                Target.user_id == user.id,
                or_(Target.is_active, Target.is_pending),
            )
            .execution_options(populate_existing=True)
        )
    )


def _own_target(
    db: Session, user: User, item: TemplateItem, state: ItemState, body: TargetPut
) -> Target:
    """Store the user's numbers. The proposal they replace is kept, marked as overridden."""
    values = {
        "weight": body.weight,
        "sets": body.sets,
        "reps": body.reps,
        "seconds": body.seconds,
    }
    stored = state.target
    if state.suggestion is not None:
        state.suggestion.is_pending = False
    if stored is not None and stored.source == TargetSource.user:
        for name, value in values.items():
            setattr(stored, name, value)
        db.flush()
        return stored
    if stored is not None:
        stored.is_active = False
        stored.status = TargetStatus.overridden
        db.flush()
    swap = stored is not None and stored.is_swap
    basis = state.history[0].session_id if state.history else None
    return add_target(
        db,
        user,
        item,
        stored.exercise if stored is not None and swap else state.exercise,
        state.last_session if swap else basis,
        is_swap=swap,
        **values,
        reason="Set by you.",
        source=TargetSource.user,
        status=TargetStatus.accepted,
    )


def put_target(
    db: Session, user: User, item_id: uuid.UUID, body: TargetPut, now: datetime
) -> Target:
    item = db.get(TemplateItem, item_id)
    if item is None or item.user_id != user.id:
        raise NotFoundError("template item")
    template = load_template(db, user, item.template_id)
    state = sync_targets(db, user, template, now).items[item.id]
    # A swap is always to an exercise measured the same way.
    if (state.exercise.tracking == Tracking.time) != (body.seconds is not None):
        raise ConflictError(f"{state.exercise.name} is measured in {_measure(state.exercise)}.")
    return _own_target(db, user, item, state, body)


def _measure(exercise: Exercise) -> str:
    return "seconds" if exercise.tracking == Tracking.time else "reps"


def put_stage(
    db: Session, user: User, ladder_id: uuid.UUID, body: StagePut, now: datetime
) -> Ladder:
    """Move a ladder to another stage. Sending the current stage again changes nothing."""
    ladder = db.scalar(
        select(Ladder)
        .where(Ladder.id == ladder_id, Ladder.user_id == user.id)
        .options(selectinload(Ladder.stages))
    )
    if ladder is None:
        raise NotFoundError("ladder")
    stage = next((s for s in ladder.stages if s.stage == body.stage), None)
    if stage is None:
        raise NotFoundError("stage")
    if stage.stage == ladder.current_stage:
        return ladder
    items = db.scalars(select(TemplateItem).where(TemplateItem.ladder_id == ladder.id)).all()
    if stage.stage > ladder.current_stage:
        # Next week's stage may be chosen as soon as this week's workout is done.
        due = [
            sync_targets(db, user, load_template(db, user, t), now).week
            for t in {i.template_id for i in items}
        ]
        if stage.earliest_week > max(due, default=1):
            raise ConflictError(f"Stage {stage.stage} opens in week {stage.earliest_week}.")

    ladder.current_stage = stage.stage
    ladder.stage_since = now
    # Suggestions and swaps were made for the old stage.
    db.execute(
        update(Target)
        .where(
            Target.template_item_id.in_([i.id for i in items]),
            or_(Target.is_pending, and_(Target.is_active, Target.is_swap)),
        )
        .values(is_active=False, is_pending=False)
    )
    db.flush()
    for item in items:
        template = load_template(db, user, item.template_id)
        state = sync_targets(db, user, template, now).items[item.id]
        if body.weight is not None and item.rep_min is not None:
            sets = state.target.sets if state.target else item.sets
            _own_target(
                db, user, item, state, TargetPut(weight=body.weight, sets=sets, reps=item.rep_min)
            )
    return ladder
