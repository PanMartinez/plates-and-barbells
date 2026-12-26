"""Plan packages: validate and preview, import, export, and the published JSON Schemas."""

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Response, status
from sqlalchemy import select

from app.api.schemas import (
    ImportResult,
    MealPlanOut,
    ProgramOut,
    ValidationReport,
)
from app.api.workout_schemas import ExerciseBrief
from app.auth.deps import CurrentUser, DbSession
from app.config import Settings, get_settings
from app.exporters import EXPORTERS, ExportFile, ExportNotFoundError
from app.importers import ImportRejectedError, PreparedImport, apply_import, prepare_import
from app.models import Exercise, MealPlan, Program
from app.packages.migrations import CURRENT_VERSION
from app.packages.schemas import package_schema, schema_path

router = APIRouter()

PackageBody = Annotated[
    dict[str, Any],
    Body(description="A plan package. Any version from 1 to the current one is accepted."),
]
Mode = Annotated[
    Literal["update", "copy"],
    Query(
        description="When the program or meal plan id already exists: update it in place, "
        "or import as a copy under a new id."
    ),
]
Activate = Annotated[
    bool | None,
    Query(
        description="Make it the active plan. Default: only if nothing is active yet, or "
        "it already is."
    ),
]


def _report(prepared: PreparedImport) -> ValidationReport:
    outcome = prepared.outcome
    preview = prepared.preview
    return ValidationReport(
        valid=outcome.valid,
        format=outcome.format,
        version_in=outcome.version_in,
        version_current=CURRENT_VERSION.get(outcome.format or ""),
        migrated=bool(
            outcome.format
            and outcome.version_in
            and outcome.version_in < CURRENT_VERSION[outcome.format]
        ),
        errors=outcome.errors,
        warnings=outcome.warnings,
        preview=preview,
        summary=preview.summary() if preview else {},
    )


@router.post("/packages/validate", response_model=ValidationReport, tags=["packages"])
def validate(
    body: PackageBody,
    user: CurrentUser,
    db: DbSession,
    mode: Mode = "update",
    activate: Activate = None,
) -> ValidationReport:
    """Step 1 of an import: check the package and preview what it would change."""
    return _report(prepare_import(db, user.id, body, mode, activate))


@router.post(
    "/packages/import",
    response_model=ImportResult,
    tags=["packages"],
    responses={422: {"model": ValidationReport, "description": "The package is not valid"}},
)
def import_package(
    body: PackageBody,
    user: CurrentUser,
    db: DbSession,
    mode: Mode = "update",
    activate: Activate = None,
) -> ImportResult | Response:
    """Step 2: apply the package. It is validated again against the current data first."""
    try:
        prepared, target_id = apply_import(db, user.id, body, mode, activate)
    except ImportRejectedError as exc:
        db.rollback()
        report = _report(PreparedImport(exc.outcome, None))
        return Response(report.model_dump_json(), status_code=422, media_type="application/json")
    db.commit()
    return ImportResult(report=_report(prepared), id=target_id)


@router.get("/schemas", tags=["schemas"])
def list_schemas(settings: Annotated[Settings, Depends(get_settings)]) -> dict[str, str]:
    """URLs of the JSON Schema for the current version of each package format."""
    base = settings.public_base_url.rstrip("/")
    return {fmt: base + schema_path(fmt, version) for fmt, version in CURRENT_VERSION.items()}


@router.get("/schemas/{fmt}/v{version}.json", tags=["schemas"])
def get_schema(
    fmt: str, version: int, settings: Annotated[Settings, Depends(get_settings)]
) -> dict[str, Any]:
    """Public, no login needed, so any AI or validator can fetch it."""
    if fmt not in CURRENT_VERSION or version != CURRENT_VERSION[fmt]:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            f"No schema for {fmt} v{version}. See /schemas for current ones.",
        )
    return package_schema(fmt, settings.public_base_url)


def _file(export: ExportFile) -> Response:
    return Response(
        export.content,
        media_type=export.media_type,
        headers={"Content-Disposition": f'attachment; filename="{export.filename}"'},
    )


@router.get("/programs", response_model=list[ProgramOut], tags=["programs"])
def list_programs(user: CurrentUser, db: DbSession) -> list[Program]:
    return list(
        db.scalars(
            select(Program)
            .where(Program.user_id == user.id)
            .order_by(Program.is_active.desc(), Program.name)
        )
    )


@router.get(
    "/programs/{program_id}/export",
    tags=["programs"],
    response_class=Response,
    responses={200: {"content": {"application/json": {}}}},
)
def export_program(program_id: uuid.UUID, user: CurrentUser, db: DbSession) -> Response:
    try:
        return _file(EXPORTERS["training-plan"].export(db, user.id, program_id=program_id))
    except ExportNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such program.") from exc


@router.get("/exercises", response_model=list[ExerciseBrief], tags=["exercises"])
def list_exercises(user: CurrentUser, db: DbSession) -> list[Exercise]:
    return list(
        db.scalars(
            select(Exercise)
            .where(Exercise.user_id == user.id, Exercise.archived_at.is_(None))
            .order_by(Exercise.name)
        )
    )


@router.get("/meal-plans", response_model=list[MealPlanOut], tags=["meal-plans"])
def list_meal_plans(user: CurrentUser, db: DbSession) -> list[MealPlan]:
    return list(
        db.scalars(
            select(MealPlan)
            .where(MealPlan.user_id == user.id)
            .order_by(MealPlan.is_active.desc(), MealPlan.name)
        )
    )


@router.get(
    "/meal-plans/{meal_plan_id}/export",
    tags=["meal-plans"],
    response_class=Response,
    responses={200: {"content": {"application/json": {}}}},
)
def export_meal_plan(meal_plan_id: uuid.UUID, user: CurrentUser, db: DbSession) -> Response:
    try:
        return _file(EXPORTERS["meal-plan"].export(db, user.id, meal_plan_id=meal_plan_id))
    except ExportNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such meal plan.") from exc


@router.get(
    "/exports/history.csv",
    tags=["exports"],
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}}},
)
def export_history(user: CurrentUser, db: DbSession) -> Response:
    """Every logged set, one row per set."""
    return _file(EXPORTERS["history-csv"].export(db, user.id))
