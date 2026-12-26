"""Reading the plan for the gym screen, and writing sessions and sets idempotently."""

import uuid
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.workout_schemas import (
    ExerciseBrief,
    ItemPlan,
    LadderOut,
    LadderStageOut,
    LastPerformance,
    ProgramBrief,
    SessionPut,
    SetOut,
    SetPut,
    TargetOut,
    TemplateBrief,
    TodayOut,
    WorkoutPlan,
)
from app.domain.schedule import (
    TemplateSlot,
    choose_today,
    effective_sets,
    is_deload,
    program_week,
    week_start,
)
from app.models import (
    Exercise,
    Ladder,
    Program,
    SetLog,
    Target,
    TemplateItem,
    User,
    WorkoutSession,
    WorkoutTemplate,
)
from app.models.enums import SessionStatus, SetType
from app.packages.training import TrainingRules


class NotFoundError(LookupError):
    pass


class ConflictError(ValueError):
    pass


def local_date(user: User, moment: datetime) -> date:
    return moment.astimezone(ZoneInfo(user.timezone)).date()


def active_program(db: Session, user_id: uuid.UUID) -> Program | None:
    return db.scalar(
        select(Program)
        .where(Program.user_id == user_id, Program.is_active)
        .options(selectinload(Program.templates))
    )


def program_brief(program: Program, today: date) -> ProgramBrief:
    week = program_week(program.start_date, today, program.weeks)
    rules = TrainingRules.model_validate(program.rules)
    return ProgramBrief(
        id=program.id,
        key=program.key,
        name=program.name,
        units=program.units.value,
        week=week,
        weeks=program.weeks,
        is_deload=is_deload(rules, week) and today >= program.start_date,
        started=today >= program.start_date,
    )


# --- Today ------------------------------------------------------------------------------------


def today_view(db: Session, user: User, now: datetime) -> TodayOut:
    today = local_date(user, now)
    in_progress = db.scalar(
        select(WorkoutSession.id)
        .where(
            WorkoutSession.user_id == user.id, WorkoutSession.status == SessionStatus.in_progress
        )
        .order_by(WorkoutSession.started_at.desc())
        .limit(1)
    )
    program = active_program(db, user.id)
    if program is None:
        return TodayOut(
            date=today,
            program=None,
            suggested=None,
            scheduled=None,
            catch_up=[],
            next_up=None,
            done_today=[],
            templates=[],
            in_progress_session_id=in_progress,
        )

    start_of_week = week_start(program.start_date, today)
    sessions = db.execute(
        select(WorkoutSession.template_id, WorkoutSession.started_at)
        .where(
            WorkoutSession.user_id == user.id,
            WorkoutSession.program_id == program.id,
            WorkoutSession.status == SessionStatus.completed,
            WorkoutSession.template_id.is_not(None),
        )
        .order_by(WorkoutSession.started_at.desc())
        .limit(50)
    ).all()
    done_week = {t for t, at in sessions if start_of_week <= local_date(user, at) <= today}
    done_today = {t for t, at in sessions if local_date(user, at) == today}

    slots = [TemplateSlot(t.id, t.weekday, t.optional, t.position) for t in program.templates]
    choice = choose_today(slots, today, start_of_week, done_week, done_today)
    briefs = {t.id: TemplateBrief.model_validate(t) for t in program.templates}

    def brief(slot: TemplateSlot | None) -> TemplateBrief | None:
        return briefs[slot.id] if slot else None

    return TodayOut(
        date=today,
        program=program_brief(program, today),
        suggested=brief(choice.suggested),
        scheduled=brief(choice.scheduled),
        catch_up=[briefs[s.id] for s in choice.catch_up],
        next_up=brief(choice.next_up),
        done_today=[briefs[s.id] for s in choice.done_today],
        templates=list(briefs.values()),
        in_progress_session_id=in_progress,
    )


# --- Workout plan -----------------------------------------------------------------------------


def last_performance(
    db: Session, user: User, exercise_id: uuid.UUID, exclude_session: uuid.UUID | None = None
) -> LastPerformance | None:
    """Working sets of the most recent completed session that included this exercise."""
    query = (
        select(WorkoutSession)
        .join(SetLog, SetLog.session_id == WorkoutSession.id)
        .where(
            WorkoutSession.user_id == user.id,
            WorkoutSession.status == SessionStatus.completed,
            SetLog.exercise_id == exercise_id,
            SetLog.set_type == SetType.working,
        )
        .order_by(WorkoutSession.started_at.desc())
        .limit(1)
    )
    if exclude_session is not None:
        query = query.where(WorkoutSession.id != exclude_session)
    session = db.scalar(query)
    if session is None:
        return None
    sets = db.scalars(
        select(SetLog)
        .where(
            SetLog.session_id == session.id,
            SetLog.exercise_id == exercise_id,
            SetLog.set_type == SetType.working,
        )
        .order_by(SetLog.set_number, SetLog.performed_at)
    ).all()
    return LastPerformance(
        session_id=session.id,
        date=local_date(user, session.started_at),
        exercise_id=exercise_id,
        sets=[SetOut.model_validate(s) for s in sets],
    )


def workout_plan(db: Session, user: User, template_id: uuid.UUID, now: datetime) -> WorkoutPlan:
    template = db.scalar(
        select(WorkoutTemplate)
        .where(WorkoutTemplate.id == template_id, WorkoutTemplate.user_id == user.id)
        .options(
            selectinload(WorkoutTemplate.program),
            selectinload(WorkoutTemplate.items).selectinload(TemplateItem.exercise),
            selectinload(WorkoutTemplate.items).selectinload(TemplateItem.alternatives),
            selectinload(WorkoutTemplate.items)
            .selectinload(TemplateItem.ladder)
            .selectinload(Ladder.stages),
        )
    )
    if template is None:
        raise NotFoundError("workout")
    program = template.program
    today = local_date(user, now)
    brief = program_brief(program, today)
    rules = TrainingRules.model_validate(program.rules)

    exercise_ids: set[uuid.UUID] = set()
    for item in template.items:
        if item.exercise_id:
            exercise_ids.add(item.exercise_id)
        exercise_ids.update(a.exercise_id for a in item.alternatives)
        if item.ladder:
            exercise_ids.update(s.exercise_id for s in item.ladder.stages)
    exercises = {e.id: e for e in db.scalars(select(Exercise).where(Exercise.id.in_(exercise_ids)))}
    targets = {
        t.template_item_id: t
        for t in db.scalars(
            select(Target).where(
                Target.template_item_id.in_([i.id for i in template.items]), Target.is_active
            )
        )
    }

    items = []
    for item in template.items:
        ladder_out = None
        if item.ladder is not None:
            ladder = item.ladder
            stages = [
                LadderStageOut(
                    stage=s.stage,
                    exercise=ExerciseBrief.model_validate(exercises[s.exercise_id]),
                    earliest_week=s.earliest_week,
                    optional=s.optional,
                    note=s.note,
                    available=brief.week >= s.earliest_week,
                )
                for s in ladder.stages
            ]
            current = next((s for s in stages if s.stage == ladder.current_stage), stages[0])
            exercise = exercises[current.exercise.id]
            ladder_out = LadderOut(
                id=ladder.id,
                key=ladder.key,
                name=ladder.name,
                note=ladder.note,
                current_stage=current.stage,
                stages=stages,
            )
        else:
            assert item.exercise_id is not None
            exercise = exercises[item.exercise_id]

        target = targets.get(item.id)
        items.append(
            ItemPlan(
                item_id=item.id,
                key=item.key,
                position=item.position,
                exercise=ExerciseBrief.model_validate(exercise),
                ladder=ladder_out,
                planned_sets=item.sets,
                sets=effective_sets(
                    rules, brief.week, item.sets, exercise.muscle_group, exercise.key
                ),
                rep_min=item.rep_min,
                rep_max=item.rep_max,
                seconds=item.seconds,
                target_rir=item.target_rir if item.target_rir is not None else rules.target_rir,
                per_side=item.per_side,
                note=item.note,
                alternatives=[
                    ExerciseBrief.model_validate(exercises[a.exercise_id])
                    for a in item.alternatives
                ],
                # A target written for another exercise (before a swap or a ladder move) is ignored.
                target=TargetOut.model_validate(target)
                if target is not None and target.exercise_id == exercise.id
                else None,
                last_time=last_performance(db, user, exercise.id),
            )
        )
    return WorkoutPlan(
        template=TemplateBrief.model_validate(template),
        program=brief,
        warmup=[{k: str(v) for k, v in w.items()} for w in program.warmup],
        items=items,
    )


# --- Sessions and sets ------------------------------------------------------------------------


def get_session(db: Session, user: User, session_id: uuid.UUID) -> WorkoutSession:
    session = db.get(WorkoutSession, session_id)
    if session is None or session.user_id != user.id:
        raise NotFoundError("session")
    return session


def put_session(db: Session, user: User, session_id: uuid.UUID, body: SessionPut) -> WorkoutSession:
    session = db.get(WorkoutSession, session_id)
    if session is not None and session.user_id != user.id:
        raise NotFoundError("session")

    if session is None:
        template = None
        if body.template_id is not None:
            template = db.get(WorkoutTemplate, body.template_id)
            if template is None or template.user_id != user.id:
                raise NotFoundError("workout")
        program = template.program if template else active_program(db, user.id)
        week = 1
        if program is not None:
            week = program_week(
                program.start_date, local_date(user, body.started_at), program.weeks
            )
        session = WorkoutSession(
            id=session_id,
            user_id=user.id,
            program_id=program.id if program else None,
            template_id=template.id if template else None,
            template_name=template.name if template else "Free workout",
            program_week=week,
            started_at=body.started_at,
        )
        db.add(session)
    elif body.template_id != session.template_id and session.template_id is not None:
        raise ConflictError("A session cannot move to another workout.")

    session.ended_at = body.ended_at
    session.status = body.status
    if body.status == SessionStatus.in_progress:
        session.ended_at = None
    db.flush()
    return session


def put_set(
    db: Session, user: User, session_id: uuid.UUID, set_id: uuid.UUID, body: SetPut
) -> SetLog:
    session = get_session(db, user, session_id)
    exercise = db.get(Exercise, body.exercise_id)
    if exercise is None or exercise.user_id != user.id:
        raise NotFoundError("exercise")
    if body.template_item_id is not None:
        item = db.get(TemplateItem, body.template_item_id)
        if (
            item is None
            or item.user_id != user.id
            or (session.template_id is not None and item.template_id != session.template_id)
        ):
            raise NotFoundError("template item")

    set_log = db.get(SetLog, set_id)
    if set_log is not None and (set_log.user_id != user.id or set_log.session_id != session.id):
        raise ConflictError("This set id belongs to another session.")
    if set_log is None:
        set_log = SetLog(id=set_id, user_id=user.id, session_id=session.id)
        db.add(set_log)
    for field in (
        "exercise_id",
        "template_item_id",
        "set_number",
        "set_type",
        "weight",
        "reps",
        "seconds",
        "rir",
        "performed_at",
    ):
        setattr(set_log, field, getattr(body, field))
    db.flush()
    return set_log


def delete_set(db: Session, user: User, session_id: uuid.UUID, set_id: uuid.UUID) -> None:
    """Idempotent: deleting a set that is already gone succeeds."""
    get_session(db, user, session_id)
    set_log = db.get(SetLog, set_id)
    if set_log is not None and set_log.user_id == user.id and set_log.session_id == session_id:
        db.delete(set_log)
        db.flush()


def session_set_counts(db: Session, session_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    rows = db.execute(
        select(SetLog.session_id, func.count())
        .where(SetLog.session_id.in_(session_ids), SetLog.set_type == SetType.working)
        .group_by(SetLog.session_id)
    ).all()
    return {session_id: n for session_id, n in rows}
