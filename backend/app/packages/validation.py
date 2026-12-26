"""Validate a raw plan package: detect its format, migrate it, check structure and references.

Every issue names the exact field (as a path such as workouts[0].items[2].reps) and says how
to fix it, so an AI or a person can correct the package on the next try.
"""

import difflib
import types
import typing
from dataclasses import dataclass, field
from typing import Any, Union, get_args, get_origin

from pydantic import BaseModel, ValidationError

from app.models.enums import Tracking
from app.packages.common import IssueModel, format_path, slugify
from app.packages.meals import MealPlanPackage
from app.packages.migrations import CURRENT_VERSION, migrate
from app.packages.training import ExerciseDef, TrainingPlanPackage

PACKAGE_MODELS: dict[str, type[TrainingPlanPackage] | type[MealPlanPackage]] = {
    "training-plan": TrainingPlanPackage,
    "meal-plan": MealPlanPackage,
}
FORMATS = tuple(PACKAGE_MODELS)


@dataclass
class ValidationOutcome:
    format: str | None
    version_in: int | None
    package: TrainingPlanPackage | MealPlanPackage | None
    issues: list[IssueModel] = field(default_factory=list)

    @property
    def errors(self) -> list[IssueModel]:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> list[IssueModel]:
        return [i for i in self.issues if i.severity == "warning"]

    @property
    def valid(self) -> bool:
        return self.package is not None and not self.errors


def validate_package(raw: Any, expected_format: str | None = None) -> ValidationOutcome:
    if not isinstance(raw, dict):
        return ValidationOutcome(
            None,
            None,
            None,
            [
                IssueModel(
                    path="(package)",
                    message="A package must be a JSON object.",
                    fix='Start the file with { "format": ..., "version": ... }.',
                )
            ],
        )

    fmt = raw.get("format")
    if fmt not in PACKAGE_MODELS:
        return ValidationOutcome(
            None,
            None,
            None,
            [
                IssueModel(
                    path="format",
                    message=f"Unknown package format {fmt!r}.",
                    fix=f"Set format to one of: {', '.join(FORMATS)}.",
                )
            ],
        )
    if expected_format and fmt != expected_format:
        return ValidationOutcome(
            fmt,
            None,
            None,
            [
                IssueModel(
                    path="format",
                    message=f"Expected a {expected_format} package, got {fmt}.",
                    fix=f"Import this file as a {fmt} package instead.",
                )
            ],
        )

    current = CURRENT_VERSION[fmt]
    version = raw.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or not 1 <= version <= current:
        return ValidationOutcome(
            fmt,
            None,
            None,
            [
                IssueModel(
                    path="version",
                    message=f"Unsupported version {version!r}.",
                    fix=f"Use a whole number from 1 to {current}; {current} is current.",
                )
            ],
        )

    migrated, version_in = migrate(raw, fmt)
    model = PACKAGE_MODELS[fmt]
    try:
        package = model.model_validate(migrated)
    except ValidationError as exc:
        issues = [_issue_from_error(err, model) for err in exc.errors()]
        return ValidationOutcome(fmt, version_in, None, issues)

    if isinstance(package, TrainingPlanPackage):
        issues = check_training(package)
    else:
        issues = check_meals(package)
    return ValidationOutcome(fmt, version_in, package, issues)


# --- Turning pydantic errors into issues with a fix -------------------------------------------


def _issue_from_error(err: Any, root: type[BaseModel]) -> IssueModel:
    loc = tuple(err["loc"])
    path = format_path(loc)
    kind = err["type"]
    ctx = err.get("ctx") or {}
    message = str(err["msg"]).removeprefix("Value error, ")
    fix: str | None = None

    if kind == "missing":
        fix = f"Add the required field '{loc[-1]}'."
    elif kind == "extra_forbidden":
        allowed = _allowed_fields(root, loc[:-1])
        guess = difflib.get_close_matches(str(loc[-1]), allowed, n=1)
        fix = f"Remove '{loc[-1]}'."
        if guess:
            fix = f"Did you mean '{guess[0]}'? Otherwise remove '{loc[-1]}'."
        if allowed:
            fix += f" Allowed fields here: {', '.join(allowed)}."
    elif kind in ("enum", "literal_error"):
        fix = f"Use one of: {ctx.get('expected', '')}."
    elif kind == "string_pattern_mismatch":
        value = err.get("input")
        suggestion = slugify(value) if isinstance(value, str) else "my_id"
        fix = f"Use lowercase letters, digits and underscores, for example '{suggestion}'."
    elif kind in ("too_short", "too_long"):
        low, high = ctx.get("min_length"), ctx.get("max_length")
        if kind == "too_short":
            message = "This list is empty." if low == 1 else f"This needs {low} entries."
            fix = f"Add at least {low}."
        else:
            message, fix = "This list is too long.", f"Keep at most {high}."
    elif kind == "string_too_short":
        message, fix = "This is empty.", "Fill it in."
    elif kind in ("greater_than", "greater_than_equal", "less_than", "less_than_equal"):
        fix = f"Change the value: it {message[0].lower() + message[1:]}."
    elif kind.startswith(("int_", "float_")):
        fix = "Use a plain JSON number, without quotes or units."
    elif kind.startswith("date"):
        fix = "Use a date as YYYY-MM-DD, for example 2027-01-04."
    elif kind.startswith("bool"):
        fix = "Use true or false, without quotes."
    elif kind == "tuple_type" or kind == "list_type":
        fix = "Use a JSON array, for example [8, 12]."
    elif kind == "value_error":
        fix = message[0].upper() + message[1:] + "."
    return IssueModel(path=path, message=message, fix=fix)


def _unwrap(annotation: Any) -> Any:
    """Strip Optional, Annotated and containers to reach the model class, if any."""
    while True:
        origin = get_origin(annotation)
        if origin is typing.Annotated:
            annotation = get_args(annotation)[0]
        elif origin in (Union, types.UnionType):
            args = [a for a in get_args(annotation) if a is not type(None)]
            annotation = args[0] if len(args) == 1 else None
        elif origin in (list, tuple):
            annotation = get_args(annotation)[0]
        else:
            return annotation


def _allowed_fields(root: type[BaseModel], loc: tuple[int | str, ...]) -> list[str]:
    current: Any = root
    for part in loc:
        if isinstance(part, int):
            continue
        if not (isinstance(current, type) and issubclass(current, BaseModel)):
            return []
        info = current.model_fields.get(part)
        if info is None:
            return []
        current = _unwrap(info.annotation)
    if isinstance(current, type) and issubclass(current, BaseModel):
        return list(current.model_fields)
    return []


# --- Reference and consistency checks ---------------------------------------------------------


def _duplicates(
    values: list[str], path_for: typing.Callable[[int], str], what: str
) -> list[IssueModel]:
    seen: set[str] = set()
    issues = []
    for index, value in enumerate(values):
        if value in seen:
            issues.append(
                IssueModel(
                    path=path_for(index),
                    message=f"Duplicate {what} {value!r}.",
                    fix=f"Give every {what} a different value.",
                )
            )
        seen.add(value)
    return issues


def check_training(pkg: TrainingPlanPackage) -> list[IssueModel]:
    issues: list[IssueModel] = []
    exercises = {e.id: e for e in pkg.exercises}
    ladders = {ladder.id: ladder for ladder in pkg.ladders}
    known = ", ".join(sorted(exercises))

    def missing_exercise(path: str, ref: str) -> IssueModel:
        guess = difflib.get_close_matches(ref, list(exercises), n=1)
        hint = f"Did you mean '{guess[0]}'? " if guess else ""
        return IssueModel(
            path=path,
            message=f"No exercise with id {ref!r} in this package.",
            fix=f"{hint}Add it to exercises, or use one of: {known}.",
        )

    issues += _duplicates(
        [e.id for e in pkg.exercises], lambda i: f"exercises[{i}].id", "exercise id"
    )
    issues += _duplicates(
        [lad.id for lad in pkg.ladders], lambda i: f"ladders[{i}].id", "ladder id"
    )
    issues += _duplicates([w.id for w in pkg.workouts], lambda i: f"workouts[{i}].id", "workout id")

    rules = pkg.rules
    for i, week in enumerate(rules.deload_weeks):
        if week > pkg.weeks:
            issues.append(
                IssueModel(
                    path=f"rules.deload_weeks[{i}]",
                    message=f"Week {week} is after the last week ({pkg.weeks}).",
                    fix=f"Use a week from 1 to {pkg.weeks}.",
                )
            )
    groups = {e.muscle_group for e in pkg.exercises}
    for i, override in enumerate(rules.set_overrides):
        base = f"rules.set_overrides[{i}]"
        if override.from_week > pkg.weeks:
            issues.append(
                IssueModel(
                    path=f"{base}.from_week",
                    message=f"Week {override.from_week} is after the last week.",
                    fix=f"Use a week from 1 to {pkg.weeks}.",
                )
            )
        for j, group in enumerate(override.muscle_groups):
            if group not in groups:
                issues.append(
                    IssueModel(
                        path=f"{base}.muscle_groups[{j}]",
                        severity="warning",
                        message=f"No exercise in this package has muscle_group {group!r}.",
                        fix=f"Use one of: {', '.join(sorted(groups))}.",
                    )
                )
        for j, ref in enumerate(override.exercises):
            if ref not in exercises:
                issues.append(missing_exercise(f"{base}.exercises[{j}]", ref))
    if rules.pain_hold and rules.pain_hold.applies_to_ladder not in ladders:
        issues.append(
            IssueModel(
                path="rules.pain_hold.applies_to_ladder",
                message=f"No ladder with id {rules.pain_hold.applies_to_ladder!r}.",
                fix=f"Use one of: {', '.join(sorted(ladders)) or '(no ladders defined)'}, "
                "or remove pain_hold.",
            )
        )

    for i, ex in enumerate(pkg.exercises):
        issues += check_exercise(ex, f"exercises[{i}]")

    for i, ladder in enumerate(pkg.ladders):
        issues += _duplicates(
            [str(s.stage) for s in ladder.stages],
            lambda j, i=i: f"ladders[{i}].stages[{j}].stage",
            "stage number",
        )
        for j, stage in enumerate(ladder.stages):
            path = f"ladders[{i}].stages[{j}]"
            if stage.exercise not in exercises:
                issues.append(missing_exercise(f"{path}.exercise", stage.exercise))
            if stage.earliest_week > pkg.weeks:
                issues.append(
                    IssueModel(
                        path=f"{path}.earliest_week",
                        message="earliest_week is after the last week.",
                        fix=f"Use a week from 1 to {pkg.weeks}.",
                    )
                )
        numbers = sorted(s.stage for s in ladder.stages)
        if numbers != list(range(1, len(numbers) + 1)) and len(set(numbers)) == len(numbers):
            issues.append(
                IssueModel(
                    path=f"ladders[{i}].stages",
                    message="Stages must be numbered 1, 2, 3... without gaps.",
                    fix="Renumber the stages starting from 1.",
                )
            )

    for wi, workout in enumerate(pkg.workouts):
        keys = workout.item_keys()
        issues += _duplicates(keys, lambda j, wi=wi: f"workouts[{wi}].items[{j}].id", "item id")
        for ii, item in enumerate(workout.items):
            path = f"workouts[{wi}].items[{ii}]"
            used: list[tuple[str, str]] = []  # (exercise id, path) whose tracking must fit
            if item.exercise is not None:
                if item.exercise not in exercises:
                    issues.append(missing_exercise(f"{path}.exercise", item.exercise))
                else:
                    used.append((item.exercise, f"{path}.exercise"))
            if item.ladder is not None:
                ladder = ladders.get(item.ladder)
                if ladder is None:
                    issues.append(
                        IssueModel(
                            path=f"{path}.ladder",
                            message=f"No ladder with id {item.ladder!r}.",
                            fix=f"Use one of: {', '.join(sorted(ladders)) or '(none defined)'}.",
                        )
                    )
                else:
                    used += [
                        (s.exercise, f"{path}.ladder")
                        for s in ladder.stages
                        if s.exercise in exercises
                    ]
            for ai, alt in enumerate(item.alternatives):
                if alt not in exercises:
                    issues.append(missing_exercise(f"{path}.alternatives[{ai}]", alt))
                elif alt == item.exercise:
                    issues.append(
                        IssueModel(
                            path=f"{path}.alternatives[{ai}]",
                            message="An exercise cannot be its own alternative.",
                            fix="Remove it from alternatives.",
                        )
                    )
                else:
                    used.append((alt, f"{path}.alternatives[{ai}]"))
            for ref, ref_path in used:
                tracking = exercises[ref].tracking
                if item.seconds is not None and tracking != Tracking.time:
                    issues.append(
                        IssueModel(
                            path=ref_path,
                            message=f"{ref!r} is tracked by {tracking}, but this item "
                            "uses seconds.",
                            fix="Use reps for this item, or a time exercise.",
                        )
                    )
                if item.reps is not None and tracking == Tracking.time:
                    issues.append(
                        IssueModel(
                            path=ref_path,
                            message=f"{ref!r} is a timed exercise, but this item uses reps.",
                            fix="Use seconds instead of reps for this item.",
                        )
                    )
            if (
                item.per_side
                and item.exercise in exercises
                and not exercises[item.exercise].unilateral
            ):
                issues.append(
                    IssueModel(
                        path=f"{path}.per_side",
                        severity="warning",
                        message=f"per_side is true but {item.exercise!r} is not unilateral.",
                        fix="Set unilateral: true on the exercise, or remove per_side.",
                    )
                )
    return issues


def check_exercise(ex: ExerciseDef, path: str) -> list[IssueModel]:
    issues = []
    if ex.tracking == Tracking.weight_reps and ex.increment == 0:
        issues.append(
            IssueModel(
                path=f"{path}.increment",
                severity="warning",
                message="increment is 0, so the weight never increases.",
                fix="Set the smallest load step, for example 2.5.",
            )
        )
    if ex.loadable and ex.tracking != Tracking.bodyweight_reps:
        issues.append(
            IssueModel(
                path=f"{path}.loadable",
                message="loadable is only for bodyweight_reps exercises.",
                fix="Remove loadable, or change tracking.",
            )
        )
    if ex.loadable and ex.increment == 0:
        issues.append(
            IssueModel(
                path=f"{path}.increment",
                message="A loadable exercise needs an increment above 0.",
                fix="Set the step for added load, for example 2.5.",
            )
        )
    return issues


def check_meals(pkg: MealPlanPackage) -> list[IssueModel]:
    issues: list[IssueModel] = []
    recipes = {r.id for r in pkg.recipes}
    known_recipes = ", ".join(sorted(recipes))
    shopping_names = {s.name for s in pkg.shopping_list}

    issues += _duplicates([r.id for r in pkg.recipes], lambda i: f"recipes[{i}].id", "recipe id")
    issues += _duplicates([d.day.value for d in pkg.days], lambda i: f"days[{i}].day", "day")
    issues += _duplicates(
        [f"{s.name} ({s.unit})" for s in pkg.shopping_list],
        lambda i: f"shopping_list[{i}].name",
        "shopping item with unit",
    )

    for ri, recipe in enumerate(pkg.recipes):
        for ii, ingredient in enumerate(recipe.ingredients):
            alias = ingredient.shopping_item
            if alias is not None and alias not in shopping_names:
                guess = difflib.get_close_matches(alias, list(shopping_names), n=1)
                hint = f"Did you mean '{guess[0]}'? " if guess else ""
                issues.append(
                    IssueModel(
                        path=f"recipes[{ri}].ingredients[{ii}].shopping_item",
                        message=f"No shopping_list item is named {alias!r}.",
                        fix=f"{hint}If this is no typo, ignore it: rebuilding the list from the "
                        "menu adds the item.",
                        severity="warning",
                    )
                )
    for di, day in enumerate(pkg.days):
        for mi, meal in enumerate(day.meals):
            if meal.recipe not in recipes:
                guess = difflib.get_close_matches(meal.recipe, list(recipes), n=1)
                hint = f"Did you mean '{guess[0]}'? " if guess else ""
                issues.append(
                    IssueModel(
                        path=f"days[{di}].meals[{mi}].recipe",
                        message=f"No recipe with id {meal.recipe!r} in this package.",
                        fix=f"{hint}Add it to recipes, or use one of: {known_recipes}.",
                    )
                )
    return issues
