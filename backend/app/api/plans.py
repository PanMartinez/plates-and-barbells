"""Training plans and the exercise library, for the editors.

A plan is edited as a plan package: read it here, change it, then send it through
POST /packages/validate and /packages/import. There is no second way to write a plan.
"""

import uuid

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import exists, or_, select, update

from app.api.schemas import ProgramOut
from app.api.workout_schemas import ExerciseOut
from app.auth.deps import CurrentUser, DbSession
from app.exporters import ExportNotFoundError
from app.exporters.plan_package import build_training_package
from app.importers.training import exercise_values
from app.models import (
    Exercise,
    LadderStage,
    Program,
    SetLog,
    TemplateItem,
    TemplateItemAlternative,
    WorkoutTemplate,
)
from app.models.base import utcnow
from app.packages.training import ExerciseDef, TrainingPlanPackage
from app.packages.validation import check_exercise

router = APIRouter()


# --- Programs ---------------------------------------------------------------------------------


@router.get("/programs", response_model=list[ProgramOut], tags=["programs"])
def list_programs(user: CurrentUser, db: DbSession) -> list[Program]:
    return list(
        db.scalars(
            select(Program)
            .where(Program.user_id == user.id)
            .order_by(Program.is_active.desc(), Program.name)
        )
    )


def _program(db: DbSession, user: CurrentUser, program_id: uuid.UUID) -> Program:
    program = db.get(Program, program_id)
    if program is None or program.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such program.")
    return program


@router.get(
    "/programs/{program_id}/package",
    response_model=TrainingPlanPackage,
    response_model_exclude_none=True,
    tags=["programs"],
)
def get_program_package(
    program_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> TrainingPlanPackage:
    """The plan for editing. Every item carries its id, so changing its exercise keeps the slot."""
    try:
        package = build_training_package(db, user.id, program_id)
    except ExportNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such program.") from exc
    for workout in package.workouts:
        for item, key in zip(workout.items, workout.item_keys(), strict=True):
            item.id = key
    return package


@router.post("/programs/{program_id}/activate", response_model=ProgramOut, tags=["programs"])
def activate_program(program_id: uuid.UUID, user: CurrentUser, db: DbSession) -> Program:
    program = _program(db, user, program_id)
    # Only one may be active at a time, so the others are switched off first.
    db.execute(
        update(Program)
        .where(Program.user_id == user.id, Program.id != program.id)
        .values(is_active=False)
    )
    program.is_active = True
    db.commit()
    return program


@router.delete("/programs/{program_id}", status_code=204, tags=["programs"])
def delete_program(program_id: uuid.UUID, user: CurrentUser, db: DbSession) -> Response:
    """Delete a plan that is not active. Logged sessions and sets are kept."""
    program = _program(db, user, program_id)
    if program.is_active:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "This is the active plan. Activate another one first."
        )
    # Items go before the ladders they point to.
    db.execute(
        TemplateItem.__table__.delete().where(
            TemplateItem.template_id.in_(
                select(WorkoutTemplate.id).where(WorkoutTemplate.program_id == program.id)
            )
        )
    )
    db.execute(Program.__table__.delete().where(Program.id == program.id))
    db.commit()
    return Response(status_code=204)


# --- Exercise library -------------------------------------------------------------------------


@router.get("/exercises", response_model=list[ExerciseOut], tags=["exercises"])
def list_exercises(user: CurrentUser, db: DbSession) -> list[Exercise]:
    return list(
        db.scalars(
            select(Exercise)
            .where(Exercise.user_id == user.id, Exercise.archived_at.is_(None))
            .order_by(Exercise.name)
        )
    )


def _in_a_plan(db: DbSession, exercise_id: uuid.UUID) -> bool:
    return bool(
        db.scalar(
            select(
                or_(
                    exists().where(TemplateItem.exercise_id == exercise_id),
                    exists().where(TemplateItemAlternative.exercise_id == exercise_id),
                    exists().where(LadderStage.exercise_id == exercise_id),
                )
            )
        )
    )


def _check(body: ExerciseDef) -> None:
    errors = [i for i in check_exercise(body, "exercise") if i.severity == "error"]
    if errors:
        raise HTTPException(status.HTTP_409_CONFLICT, errors[0].message)


@router.post("/exercises", response_model=ExerciseOut, status_code=201, tags=["exercises"])
def create_exercise(body: ExerciseDef, user: CurrentUser, db: DbSession) -> Exercise:
    _check(body)
    for other in db.scalars(select(Exercise).where(Exercise.user_id == user.id)):
        if other.key == body.id or other.name.casefold() == body.name.casefold():
            if other.archived_at is None or other.tracking != body.tracking:
                raise HTTPException(
                    status.HTTP_409_CONFLICT, f"'{other.name}' already exists. Use another name."
                )
            # It was archived: bring it back, with its history.
            for name, value in exercise_values(body).items():
                setattr(other, name, value)
            other.archived_at = None
            db.commit()
            return other
    exercise = Exercise(user_id=user.id, key=body.id, **exercise_values(body))
    db.add(exercise)
    db.commit()
    return exercise


def _exercise(db: DbSession, user: CurrentUser, exercise_id: uuid.UUID) -> Exercise:
    exercise = db.get(Exercise, exercise_id)
    if exercise is None or exercise.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such exercise.")
    return exercise


@router.put("/exercises/{exercise_id}", response_model=ExerciseOut, tags=["exercises"])
def update_exercise(
    exercise_id: uuid.UUID, body: ExerciseDef, user: CurrentUser, db: DbSession
) -> Exercise:
    """Edit an exercise everywhere it is used. Its id never changes."""
    exercise = _exercise(db, user, exercise_id)
    _check(body)
    if body.tracking != exercise.tracking and (
        _in_a_plan(db, exercise.id)
        or db.scalar(select(exists().where(SetLog.exercise_id == exercise.id)))
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Tracking cannot change once the exercise is in a plan or has logged sets. "
            "Create a new exercise instead.",
        )
    for name, value in exercise_values(body).items():
        setattr(exercise, name, value)
    db.commit()
    return exercise


@router.delete("/exercises/{exercise_id}", status_code=204, tags=["exercises"])
def archive_exercise(exercise_id: uuid.UUID, user: CurrentUser, db: DbSession) -> Response:
    """Take an exercise out of the library. Its logged sets are kept."""
    exercise = _exercise(db, user, exercise_id)
    if _in_a_plan(db, exercise.id):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "This exercise is used in a plan. Remove it there first."
        )
    exercise.archived_at = utcnow()
    db.commit()
    return Response(status_code=204)
