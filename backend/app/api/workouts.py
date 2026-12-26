"""Endpoints for the gym: today, a workout's plan, and session and set writes.

Session and set writes are PUTs keyed by ids the client generates, so the offline queue can
replay them any number of times without creating duplicates.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import select

from app.api.workout_schemas import (
    ExerciseBrief,
    LastPerformance,
    SessionOut,
    SessionPut,
    SessionSummary,
    SetOut,
    SetPut,
    TodayOut,
    WorkoutPlan,
)
from app.auth.deps import CurrentUser, DbSession
from app.models import Exercise, WorkoutSession
from app.models.base import utcnow
from app.models.enums import SessionStatus
from app.services import workouts as svc

router = APIRouter(tags=["workouts"])


def _not_found(exc: svc.NotFoundError) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"No such {exc.args[0]}.")


@router.get("/today", response_model=TodayOut)
def today(user: CurrentUser, db: DbSession) -> TodayOut:
    return svc.today_view(db, user, utcnow())


@router.get("/workouts/{template_id}/plan", response_model=WorkoutPlan)
def workout_plan(template_id: uuid.UUID, user: CurrentUser, db: DbSession) -> WorkoutPlan:
    """Everything the gym screen needs for one workout: targets, last time, alternatives."""
    try:
        return svc.workout_plan(db, user, template_id, utcnow())
    except svc.NotFoundError as exc:
        raise _not_found(exc) from exc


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
    limit: Annotated[int, Query(ge=1, le=200)] = 20,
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
    db.refresh(session, ["sets"])
    return session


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
