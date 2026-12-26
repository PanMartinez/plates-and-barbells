"""Endpoints for the gym: today, a workout's plan, and session and set writes.

Session and set writes are PUTs keyed by ids the client generates, so the offline queue can
replay them any number of times without creating duplicates.
"""

import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import select

from app.api.workout_schemas import (
    ExerciseBrief,
    LadderStageSet,
    LastPerformance,
    PainNextDayPut,
    ReportOut,
    ReportPut,
    SessionOut,
    SessionPut,
    SessionSummary,
    SetOut,
    SetPut,
    StagePut,
    TargetOut,
    TargetPut,
    TargetsAccept,
    TargetsDismiss,
    TodayOut,
    WorkoutPlan,
)
from app.auth.deps import CurrentUser, DbSession
from app.models import Exercise, SessionReport, Target, WorkoutSession
from app.models.base import utcnow
from app.models.enums import SessionStatus
from app.services import targets
from app.services import workouts as svc

router = APIRouter(tags=["workouts"])
log = logging.getLogger(__name__)


def _not_found(exc: svc.NotFoundError) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"No such {exc.args[0]}.")


@router.get("/today", response_model=TodayOut)
def today(user: CurrentUser, db: DbSession) -> TodayOut:
    return svc.today_view(db, user, utcnow())


@router.get("/workouts/{template_id}/plan", response_model=WorkoutPlan)
def workout_plan(template_id: uuid.UUID, user: CurrentUser, db: DbSession) -> WorkoutPlan:
    """Everything the gym screen needs for one workout: targets, last time, alternatives."""
    try:
        plan = svc.workout_plan(db, user, template_id, utcnow())
    except svc.NotFoundError as exc:
        raise _not_found(exc) from exc
    db.commit()  # reading a plan also brings its targets up to date
    return plan


@router.get("/exercises/{exercise_id}", response_model=ExerciseBrief, tags=["exercises"])
def get_exercise(exercise_id: uuid.UUID, user: CurrentUser, db: DbSession) -> Exercise:
    exercise = db.get(Exercise, exercise_id)
    if exercise is None or exercise.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such exercise.")
    return exercise


@router.get(
    "/exercises/{exercise_id}/last", response_model=LastPerformance | None, tags=["exercises"]
)
def exercise_last(
    exercise_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    exclude_session: Annotated[uuid.UUID | None, Query()] = None,
) -> LastPerformance | None:
    """The working sets of the last completed session with this exercise, used after a swap."""
    return svc.last_performance(db, user, exercise_id, exclude_session)


@router.get("/sessions", response_model=list[SessionSummary])
def list_sessions(
    user: CurrentUser,
    db: DbSession,
    status_filter: Annotated[SessionStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 20,
) -> list[SessionSummary]:
    query = select(WorkoutSession).where(WorkoutSession.user_id == user.id)
    if status_filter is not None:
        query = query.where(WorkoutSession.status == status_filter)
    sessions = list(db.scalars(query.order_by(WorkoutSession.started_at.desc()).limit(limit)))
    counts = svc.session_set_counts(db, [s.id for s in sessions])
    return [
        SessionSummary(
            id=s.id,
            template_id=s.template_id,
            template_name=s.template_name,
            program_week=s.program_week,
            started_at=s.started_at,
            ended_at=s.ended_at,
            status=s.status,
            set_count=counts.get(s.id, 0),
        )
        for s in sessions
    ]


@router.get("/sessions/{session_id}", response_model=SessionOut)
def get_session(session_id: uuid.UUID, user: CurrentUser, db: DbSession) -> WorkoutSession:
    try:
        session = svc.get_session(db, user, session_id)
    except svc.NotFoundError as exc:
        raise _not_found(exc) from exc
    db.refresh(session, ["sets"])
    return session


@router.put("/sessions/{session_id}", response_model=SessionOut)
def put_session(
    session_id: uuid.UUID, body: SessionPut, user: CurrentUser, db: DbSession
) -> WorkoutSession:
    """Start, update, finish or abandon a session. The id comes from the client."""
    try:
        session = svc.put_session(db, user, session_id, body)
    except svc.NotFoundError as exc:
        raise _not_found(exc) from exc
    except svc.ConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    db.commit()
    if session.status == SessionStatus.completed and session.template_id is not None:
        try:
            template = targets.load_template(db, user, session.template_id)
            targets.sync_targets(db, user, template, utcnow())
            db.commit()
        except Exception:
            # The workout is saved. An error here must not make the phone resend it forever and
            # block every write queued behind it; the targets are worked out again on next read.
            db.rollback()
            log.exception("Could not update targets after session %s", session_id)
    db.refresh(session, ["sets"])
    return session


@router.put("/sessions/{session_id}/report", response_model=ReportOut, tags=["reports"])
def put_report(
    session_id: uuid.UUID, body: ReportPut, user: CurrentUser, db: DbSession
) -> SessionReport:
    try:
        report = svc.put_report(db, user, session_id, body)
    except svc.NotFoundError as exc:
        raise _not_found(exc) from exc
    db.commit()
    return report


@router.put("/sessions/{session_id}/pain-next-day", response_model=ReportOut, tags=["reports"])
def put_pain_next_day(
    session_id: uuid.UUID, body: PainNextDayPut, user: CurrentUser, db: DbSession
) -> SessionReport:
    """The answer to the question asked on a later day, or null when it is skipped."""
    try:
        report = svc.put_pain_next_day(db, user, session_id, body, utcnow())
    except svc.NotFoundError as exc:
        raise _not_found(exc) from exc
    db.commit()
    return report


@router.post("/targets/accept", response_model=list[TargetOut], tags=["targets"])
def accept_targets(body: TargetsAccept, user: CurrentUser, db: DbSession) -> list[Target]:
    """Accept proposed targets. Any that were replaced in the meantime are left out."""
    accepted = targets.accept_targets(db, user, body.ids)
    db.commit()
    return accepted


@router.post("/targets/dismiss", status_code=status.HTTP_204_NO_CONTENT, tags=["targets"])
def dismiss_targets(body: TargetsDismiss, user: CurrentUser, db: DbSession) -> Response:
    """Drop an AI's suggestions, or accepted targets: the rules then propose again."""
    targets.dismiss_targets(db, user, body.ids)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/items/{item_id}/target", response_model=TargetOut, tags=["targets"])
def put_target(item_id: uuid.UUID, body: TargetPut, user: CurrentUser, db: DbSession) -> Target:
    """Set your own target. It stands until the exercise is next done."""
    try:
        target = targets.put_target(db, user, item_id, body, utcnow())
    except svc.NotFoundError as exc:
        raise _not_found(exc) from exc
    except svc.ConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    db.commit()
    return target


@router.put("/ladders/{ladder_id}/stage", response_model=LadderStageSet, tags=["targets"])
def put_ladder_stage(
    ladder_id: uuid.UUID, body: StagePut, user: CurrentUser, db: DbSession
) -> LadderStageSet:
    """Move a ladder to another stage, with an optional first weight."""
    try:
        ladder = targets.put_stage(db, user, ladder_id, body, utcnow())
    except svc.NotFoundError as exc:
        raise _not_found(exc) from exc
    except svc.ConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    db.commit()
    return LadderStageSet(id=ladder.id, current_stage=ladder.current_stage)


@router.put("/sessions/{session_id}/sets/{set_id}", response_model=SetOut)
def put_set(
    session_id: uuid.UUID, set_id: uuid.UUID, body: SetPut, user: CurrentUser, db: DbSession
) -> SetOut:
    try:
        set_log = svc.put_set(db, user, session_id, set_id, body)
    except svc.NotFoundError as exc:
        raise _not_found(exc) from exc
    except svc.ConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    db.commit()
    return SetOut.model_validate(set_log)


@router.delete("/sessions/{session_id}/sets/{set_id}", status_code=204)
def delete_set(
    session_id: uuid.UUID, set_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> Response:
    try:
        svc.delete_set(db, user, session_id, set_id)
    except svc.NotFoundError as exc:
        raise _not_found(exc) from exc
    db.commit()
    return Response(status_code=204)
