"""The AI authoring guide must match the code: its examples import, its field tables are right."""

import json
import re
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from pydantic import BaseModel
from pydantic_core import PydanticUndefined

from app.api.ai_schemas import AiTarget, AiTargets
from app.packages import meals, training
from app.packages.schemas import package_schema
from app.packages.validation import validate_package

GUIDE = Path(__file__).resolve().parents[2] / "docs" / "ai-authoring-guide.md"
TEXT = GUIDE.read_text(encoding="utf-8")
EXAMPLES = dict(re.findall(r"```json ([a-z-]+)\n(.*?)```", TEXT, re.S))

TABLES: dict[str, type[BaseModel]] = {
    "training-plan": training.TrainingPlanPackage,
    "rules": training.TrainingRules,
    "rules.set_overrides": training.SetOverride,
    "rules.pain_hold": training.PainHold,
    "warmup": training.WarmupItem,
    "exercises": training.ExerciseDef,
    "ladders": training.LadderDef,
    "ladders.stages": training.LadderStageDef,
    "workouts": training.WorkoutDef,
    "workouts.items": training.ItemDef,
    "meal-plan": meals.MealPlanPackage,
    "daily_targets": meals.DailyTargets,
    "recipes": meals.RecipeDef,
    "recipes.nutrition": meals.Nutrition,
    "recipes.ingredients": meals.IngredientDef,
    "days": meals.DayDef,
    "days.meals": meals.MealDef,
    "shopping_list": meals.ShoppingItemDef,
    "prep_sessions": meals.PrepSessionDef,
}


def table(heading: str) -> dict[str, tuple[str, str]]:
    """Field -> (required, default) from the table under a heading."""
    section = re.split(r"\n#{2,3} ", TEXT.split(f"\n### {heading}\n", 1)[1], maxsplit=1)[0]
    rows = re.findall(r"^\| `(\w+)` \|[^|]*\| (yes|no) \|([^|]*)\|", section, re.M)
    return {name: (required, default.strip()) for name, required, default in rows}


@pytest.mark.parametrize("fmt", ["training-plan", "meal-plan"])
def test_examples_import_without_a_warning(fmt: str) -> None:
    example = json.loads(EXAMPLES[fmt])
    schema = package_schema(fmt, "https://api.example.com")
    Draft202012Validator.check_schema(schema)
    assert not list(Draft202012Validator(schema).iter_errors(example))
    outcome = validate_package(example)
    assert outcome.valid and outcome.issues == []


def test_examples_import_through_the_api(client: TestClient, auth: dict[str, str]) -> None:
    for fmt in ("training-plan", "meal-plan"):
        body = json.loads(EXAMPLES[fmt])
        assert client.post("/packages/import", json=body, headers=auth).status_code == 200


@pytest.mark.parametrize("heading", TABLES)
def test_field_tables_match_the_code(heading: str) -> None:
    fields = TABLES[heading].model_fields
    documented = table(heading)
    assert set(documented) == set(fields)
    for name, field in fields.items():
        required, default = documented[name]
        assert (required == "yes") == field.is_required(), name
        value: Any = field.default
        if value in (None, PydanticUndefined):
            assert not re.fullmatch(r"`(\d.*|true|false)`", default), name
        else:
            expected = str(value).lower() if isinstance(value, bool) else str(value)
            assert default == f"`{expected}`", name


def test_the_targets_example_fits_the_training_example() -> None:
    reply = AiTargets.model_validate(json.loads(EXAMPLES["targets"]))
    workouts = {w["id"]: w for w in json.loads(EXAMPLES["training-plan"])["workouts"]}
    items = {i.get("exercise") or i["ladder"] for i in workouts[reply.workout]["items"]}
    assert {t.item for t in reply.targets} <= items
    for name in set(AiTarget.model_fields) - {"seconds"}:
        assert f"`targets[].{name}`" in TEXT


def test_the_guide_is_public(client: TestClient) -> None:
    response = client.get("/authoring-guide")
    assert response.status_code == 200 and response.text == TEXT
    assert response.headers["content-type"].startswith("text/markdown")
