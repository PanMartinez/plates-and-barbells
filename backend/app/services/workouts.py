"""Reading the plan for the gym screen, and writing sessions and sets idempotently."""

import uuid
from datetime import date, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.api.workout_schemas import (
    ExerciseBrief,
    ItemPlan,
    LadderMove,
    LadderOut,
    LadderStageOut,
    LastPerformance,
    PainCheck,
    PainNextDayPut,
    ProgramBrief,
    ReportPut,
    SessionPut,
    SetOut,
    SetPut,
    SuggestionOut,
    SwapOut,
    TargetOut,
    TargetReview,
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
    Program,
    SessionReport,
    SetLog,
    Target,
    TemplateItem,
    User,
    WorkoutSession,
    WorkoutTemplate,
)
from app.models.enums import SessionStatus, SetType, TargetStatus
from app.packages.training import TrainingRules
from app.services.common import ConflictError, NotFoundError, local_date
from app.services.targets import current_stage, load_template, sync_targets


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
        pain_check=pain_check(db, user, program, today),
        reviews=[
            TargetReview(template=briefs[template_id], proposed=n)
            for template_id, n in db.execute(
                select(TemplateItem.template_id, func.count(TemplateItem.id.distinct()))
                .join(Target, Target.template_item_id == TemplateItem.id)
                .where(
                    TemplateItem.template_id.in_(briefs),
                    or_(Target.is_active, Target.is_pending),
                    Target.status == TargetStatus.proposed,
                )
                .group_by(TemplateItem.template_id)
            )
        ],
    )


def pain_check(db: Session, user: User, program: Program, today: date) -> PainCheck | None:
    """The last session, if it was on an earlier day and the next-day question is still open.

    Asked only when the plan has a pain rule that uses the answer.
    """
    rule = TrainingRules.model_validate(program.rules).pain_hold
    if rule is None or rule.next_morning_above is None:
        return None
    ladder = next((x.name for x in program.ladders if x.key == rule.applies_to_ladder), None)
    if ladder is None:
        return None
    last = db.scalar(
        select(WorkoutSession)
        .where(WorkoutSession.user_id == user.id, WorkoutSession.status == SessionStatus.completed)
        .order_by(WorkoutSession.started_at.desc())
        .limit(1)
        .options(selectinload(WorkoutSession.report))
    )
    if last is None or local_date(user, last.started_at) >= today:
        return None
    if last.report is not None and last.report.pain_next_day_at is not None:
        return None
    return PainCheck(
        session_id=last.id,
        template_name=last.template_name,
        date=local_date(user, last.started_at),
        ladder=ladder,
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


def soreness_groups(db: Session, user: User) -> list[str]:
    """Muscle groups worked in the last completed session."""
    last = (
        select(WorkoutSession.id)
        .where(WorkoutSession.user_id == user.id, WorkoutSession.status == SessionStatus.completed)
        .order_by(WorkoutSession.started_at.desc())
        .limit(1)
        .scalar_subquery()
    )
    return list(
        db.scalars(
            select(Exercise.muscle_group)
            .join(SetLog, SetLog.exercise_id == Exercise.id)
            .where(SetLog.session_id == last)
            .distinct()
            .order_by(Exercise.muscle_group)
        )
    )


def workout_plan(db: Session, user: User, template_id: uuid.UUID, now: datetime) -> WorkoutPlan:
    template = load_template(db, user, template_id)
    program = template.program
    brief = program_brief(program, local_date(user, now))
    rules = TrainingRules.model_validate(program.rules)
    state = sync_targets(db, user, template, now)

    alternative_ids = {a.exercise_id for item in template.items for a in item.alternatives}
    alternatives = {
        e.id: e for e in db.scalars(select(Exercise).where(Exercise.id.in_(alternative_ids)))
    }

    items = []
    for item in template.items:
        entry = state.items[item.id]
        exercise = entry.exercise
        ladder_out = None
        if item.ladder is not None:
            move = entry.move
            ladder_out = LadderOut(
                id=item.ladder.id,
                key=item.ladder.key,
                name=item.ladder.name,
                note=item.ladder.note,
                current_stage=current_stage(item.ladder).stage,
                stages=[
                    LadderStageOut(
                        stage=s.stage,
                        exercise=ExerciseBrief.model_validate(s.exercise),
                        earliest_week=s.earliest_week,
                        optional=s.optional,
                        note=s.note,
                        available=brief.week >= s.earliest_week,
                    )
                    for s in item.ladder.stages
                ],
                move=LadderMove(
                    stage=move.stage.stage,
                    exercise=ExerciseBrief.model_validate(move.stage.exercise),
                    weight=float(move.weight) if move.weight is not None else None,
                    reason=move.reason,
                )
                if move
                else None,
            )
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
                rest_seconds=item.rest_seconds,
                target_rir=item.target_rir if item.target_rir is not None else rules.target_rir,
                per_side=item.per_side,
                note=item.note,
                alternatives=[
                    ExerciseBrief.model_validate(alternatives[a.exercise_id])
                    for a in item.alternatives
                ],
                target=TargetOut.model_validate(entry.target) if entry.target else None,
                swap=SwapOut(
                    exercise=ExerciseBrief.model_validate(entry.target.exercise),
                    last_time=last_performance(db, user, entry.target.exercise_id),
                )
                if entry.target and entry.target.is_swap
                else None,
                suggestion=SuggestionOut.model_validate(entry.suggestion)
                if entry.suggestion
                else None,
                last_time=last_performance(db, user, exercise.id),
            )
        )
    return WorkoutPlan(
        template=TemplateBrief.model_validate(template),
        program=brief,
        warmup=[{k: str(v) for k, v in w.items()} for w in program.warmup],
        items=items,
        pain_hold=state.hold.reason if state.hold else None,
        soreness_groups=soreness_groups(db, user),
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
            # A workout removed from the plan meanwhile must not cost the user the session.
            if template is not None and template.user_id != user.id:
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
    # A slot removed from the plan meanwhile: keep the set, without the link.
    item = db.get(TemplateItem, body.template_item_id) if body.template_item_id else None
    if item is not None and (
        item.user_id != user.id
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
        "set_number",
        "set_type",
        "weight",
        "reps",
        "seconds",
        "rir",
        "performed_at",
    ):
        setattr(set_log, field, getattr(body, field))
    set_log.template_item_id = item.id if item is not None else None
    db.flush()
    return set_log


def delete_set(db: Session, user: User, session_id: uuid.UUID, set_id: uuid.UUID) -> None:
    """Idempotent: deleting a set that is already gone succeeds."""
    get_session(db, user, session_id)
    set_log = db.get(SetLog, set_id)
    if set_log is not None and set_log.user_id == user.id and set_log.session_id == session_id:
        db.delete(set_log)
        db.flush()


def _report(db: Session, session: WorkoutSession) -> SessionReport:
    report = db.scalar(select(SessionReport).where(SessionReport.session_id == session.id))
    if report is None:
        report = SessionReport(user_id=session.user_id, session_id=session.id, soreness={})
        db.add(report)
    return report


def put_report(db: Session, user: User, session_id: uuid.UUID, body: ReportPut) -> SessionReport:
    report = _report(db, get_session(db, user, session_id))
    report.pain = body.pain
    report.effort = body.effort
    report.energy = body.energy
    report.sleep = body.sleep
    report.soreness = {group: level.value for group, level in body.soreness.items()}
    report.note = body.note or None
    db.flush()
    return report


def put_pain_next_day(
    db: Session, user: User, session_id: uuid.UUID, body: PainNextDayPut, now: datetime
) -> SessionReport:
    report = _report(db, get_session(db, user, session_id))
    report.pain_next_day = body.pain
    report.pain_next_day_at = now
    db.flush()
    return report


def session_set_counts(db: Session, session_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    rows = db.execute(
        select(SetLog.session_id, func.count())
        .where(SetLog.session_id.in_(session_ids), SetLog.set_type == SetType.working)
        .group_by(SetLog.session_id)
    ).all()
    return {session_id: n for session_id, n in rows}
