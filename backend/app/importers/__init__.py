"""The single import path for plan packages, used by the API, the MCP server and first start."""

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.importers.meals import MealImportPlan, apply_meal_import, plan_meal_import
from app.importers.preview import ImportPreview
from app.importers.training import (
    ImportMode,
    TrainingImportPlan,
    apply_training_import,
    plan_training_import,
)
from app.packages.meals import MealPlanPackage
from app.packages.training import TrainingPlanPackage
from app.packages.validation import ValidationOutcome, validate_package


@dataclass
class PreparedImport:
    outcome: ValidationOutcome
    plan: TrainingImportPlan | MealImportPlan | None

    @property
    def preview(self) -> ImportPreview | None:
        return self.plan.preview if self.plan else None


class ImportRejectedError(Exception):
    def __init__(self, outcome: ValidationOutcome) -> None:
        super().__init__("The package is not valid.")
        self.outcome = outcome


def prepare_import(
    db: Session,
    user_id: uuid.UUID,
    raw: Any,
    mode: ImportMode = "update",
    activate: bool | None = None,
    expected_format: str | None = None,
) -> PreparedImport:
    """Step 1: validate and preview. Changes nothing."""
    outcome = validate_package(raw, expected_format)
    if not outcome.valid:
        return PreparedImport(outcome, None)
    pkg = outcome.package
    plan: TrainingImportPlan | MealImportPlan
    if isinstance(pkg, TrainingPlanPackage):
        plan = plan_training_import(db, user_id, pkg, mode, activate)
    else:
        assert isinstance(pkg, MealPlanPackage)
        plan = plan_meal_import(db, user_id, pkg, mode, activate)
    return PreparedImport(outcome, plan)


def apply_import(
    db: Session,
    user_id: uuid.UUID,
    raw: Any,
    mode: ImportMode = "update",
    activate: bool | None = None,
    expected_format: str | None = None,
) -> tuple[PreparedImport, uuid.UUID]:
    """Step 2: validate again against the current data, then apply. The caller commits."""
    prepared = prepare_import(db, user_id, raw, mode, activate, expected_format)
    plan = prepared.plan
    if plan is None:
        raise ImportRejectedError(prepared.outcome)
    if isinstance(plan, TrainingImportPlan):
        return prepared, apply_training_import(db, user_id, plan).id
    return prepared, apply_meal_import(db, user_id, plan).id
