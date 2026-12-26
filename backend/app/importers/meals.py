"""Import a validated meal-plan package: plan the changes (the preview), then apply them.

Recipes are a per-user library, matched by id then by name, and never deleted by an import.
Re-importing a meal plan with the same id updates it: the menu and prep sessions are replaced,
the package's shopping list replaces the manual items (keeping ticks on unchanged items), and
items built from the menu are left for "rebuild from menu".
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal, Protocol

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from app.importers.preview import ImportPreview, PreviewChange
from app.importers.training import ImportMode, _diff
from app.models import (
    MealPlan,
    MenuEntry,
    PrepSession,
    PrepStep,
    Recipe,
    RecipeIngredient,
    ShoppingItem,
)
from app.models.enums import ShoppingItemSource
from app.packages.meals import (
    DailyTargets,
    DayDef,
    MealPlanPackage,
    PrepSessionDef,
    RecipeDef,
)


def dec(value: float | None) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def recipe_values(d: RecipeDef) -> dict[str, Any]:
    return {
        "name": d.name,
        "minutes": d.minutes,
        "servings": d.servings,
        "kcal": dec(d.nutrition.kcal),
        "protein_g": dec(d.nutrition.protein_g),
        "carbs_g": dec(d.nutrition.carbs_g),
        "fat_g": dec(d.nutrition.fat_g),
        "steps": list(d.steps),
    }


def recipe_ingredients(user_id: uuid.UUID, d: RecipeDef) -> list[RecipeIngredient]:
    return [
        RecipeIngredient(
            user_id=user_id,
            position=i,
            name=ing.name,
            amount=dec(ing.amount),
            unit=ing.unit,
            note=ing.note,
            pantry=ing.pantry,
            shopping_item=ing.shopping_item,
        )
        for i, ing in enumerate(d.ingredients)
    ]


class PlanFields(Protocol):
    """What a package and the meal-plan editor have in common."""

    description: str | None
    daily_targets: DailyTargets | None
    days: list[DayDef]
    prep_sessions: list[PrepSessionDef]
    notes: list[str]


def write_plan(plan: MealPlan, d: PlanFields, recipes: Mapping[str, Recipe]) -> None:
    """Replace the menu, targets, prep sessions and notes. recipes is keyed as in the menu."""
    targets = d.daily_targets or DailyTargets()
    plan.description = d.description
    plan.target_kcal = dec(targets.kcal)
    plan.target_protein_g = dec(targets.protein_g)
    plan.target_carbs_g = dec(targets.carbs_g)
    plan.target_fat_g = dec(targets.fat_g)
    plan.notes = list(d.notes)

    meals = [(day.day, meal) for day in d.days for meal in day.meals]
    plan.menu = [
        MenuEntry(
            user_id=plan.user_id,
            day=day,
            slot=meal.slot,
            position=position,
            recipe_id=recipes[meal.recipe].id,
            servings=dec(meal.servings),
        )
        for position, (day, meal) in enumerate(meals)
    ]

    # A step that is still there keeps its tick.
    done = {(p.day, s.text) for p in plan.prep_sessions for s in p.steps if s.done}
    plan.prep_sessions = [
        PrepSession(
            user_id=plan.user_id,
            day=p.day,
            title=p.title,
            minutes=p.minutes,
            position=i,
            steps=[
                PrepStep(user_id=plan.user_id, position=j, text=t, done=(p.day, t) in done)
                for j, t in enumerate(p.steps)
            ],
        )
        for i, p in enumerate(d.prep_sessions)
    ]


def _ingredient_rows(recipe: Recipe) -> list[tuple[Any, ...]]:
    return [
        (i.name, i.amount, i.unit, i.note, i.pantry, i.shopping_item) for i in recipe.ingredients
    ]


@dataclass
class MealImportPlan:
    package: MealPlanPackage
    preview: ImportPreview
    recipes: dict[str, Recipe | None] = field(default_factory=dict)
    existing_plan: MealPlan | None = None


def plan_meal_import(
    db: Session,
    user_id: uuid.UUID,
    pkg: MealPlanPackage,
    mode: ImportMode = "update",
    activate: bool | None = None,
) -> MealImportPlan:
    changes: list[PreviewChange] = []
    clashes: list[str] = []

    library = list(
        db.scalars(
            select(Recipe)
            .where(Recipe.user_id == user_id)
            .options(selectinload(Recipe.ingredients))
        )
    )
    by_key = {r.key: r for r in library}
    by_name = {r.name.casefold(): r for r in library}
    package_keys = {d.id for d in pkg.recipes}
    matched: dict[str, Recipe | None] = {}
    used: set[uuid.UUID] = set()
    for d in pkg.recipes:
        existing = by_key.get(d.id)
        matched_by: Literal["id", "name"] | None = "id" if existing else None
        if existing is None:
            candidate = by_name.get(d.name.casefold())
            if candidate is not None and candidate.key not in package_keys:
                existing, matched_by = candidate, "name"
        if existing is not None and existing.id in used:
            existing, matched_by = None, None
        matched[d.id] = existing
        if existing is None:
            changes.append(
                PreviewChange(
                    entity="recipe",
                    key=d.id,
                    name=d.name,
                    action="create",
                    details=[f"{len(d.ingredients)} ingredients"],
                )
            )
            continue
        used.add(existing.id)
        diff = _diff(existing, recipe_values(d))
        new_rows = [
            (i.name, dec(i.amount), i.unit, i.note, i.pantry, i.shopping_item)
            for i in d.ingredients
        ]
        if new_rows != _ingredient_rows(existing):
            diff.append("ingredients changed")
        changes.append(
            PreviewChange(
                entity="recipe",
                key=existing.key,
                name=d.name,
                action="update" if diff else "unchanged",
                matched_by=matched_by,
                details=diff,
            )
        )
        if matched_by == "name":
            clashes.append(
                f"Recipe '{d.name}' already exists with id '{existing.key}'; "
                f"the package id '{d.id}' will use it."
            )

    existing_plan = db.scalar(
        select(MealPlan)
        .where(MealPlan.user_id == user_id, MealPlan.key == pkg.id)
        .options(selectinload(MealPlan.shopping_items))
    )
    target_key, target_name = pkg.id, pkg.name
    action: Literal["create", "update", "copy"] = "create"
    if existing_plan is not None:
        if mode == "copy":
            taken = set(db.scalars(select(MealPlan.key).where(MealPlan.user_id == user_id)))
            n, target_key = 1, f"{pkg.id[:58]}_copy"
            while target_key in taken:
                n += 1
                target_key = f"{pkg.id[:56]}_copy_{n}"
            action, target_name, existing_plan = "copy", f"{pkg.name} (copy)", None
        else:
            action = "update"
            clashes.append(
                f"Meal plan '{existing_plan.name}' ({pkg.id}) already exists and will "
                "be updated: its menu, prep sessions and hand-added shopping items "
                "are replaced by the package."
            )
    changes.insert(
        0,
        PreviewChange(
            entity="meal_plan",
            key=target_key,
            name=target_name,
            action="update" if action == "update" else "create",
            details=[
                f"{sum(len(d.meals) for d in pkg.days)} menu entries",
                f"{len(pkg.shopping_list)} shopping items",
                f"{len(pkg.prep_sessions)} prep sessions",
            ],
        ),
    )

    active = db.scalar(select(MealPlan).where(MealPlan.user_id == user_id, MealPlan.is_active))
    if activate is None:
        will_activate = active is None or (
            existing_plan is not None and active.id == existing_plan.id
        )
    else:
        will_activate = activate
    if (
        will_activate
        and active is not None
        and (existing_plan is None or active.id != existing_plan.id)
    ):
        clashes.append(f"'{active.name}' stops being the active meal plan.")

    preview = ImportPreview(
        format="meal-plan",
        target_key=target_key,
        target_name=target_name,
        action=action,
        will_activate=will_activate,
        changes=changes,
        clashes=clashes,
    )
    return MealImportPlan(pkg, preview, matched, existing_plan)


def apply_meal_import(db: Session, user_id: uuid.UUID, plan: MealImportPlan) -> MealPlan:
    """Apply a plan made by plan_meal_import. The caller commits."""
    pkg, preview = plan.package, plan.preview

    recipes: dict[str, Recipe] = {}
    for d in pkg.recipes:
        recipe = plan.recipes.get(d.id)
        if recipe is None:
            recipe = Recipe(user_id=user_id, key=d.id)
            db.add(recipe)
        for name, value in recipe_values(d).items():
            setattr(recipe, name, value)
        recipe.ingredients = recipe_ingredients(user_id, d)
        recipes[d.id] = recipe
    db.flush()

    meal_plan = plan.existing_plan
    if meal_plan is None:
        meal_plan = MealPlan(user_id=user_id, key=preview.target_key)
        db.add(meal_plan)
    meal_plan.name = preview.target_name
    write_plan(meal_plan, pkg, recipes)

    previous = {(s.name, s.unit): s.checked for s in meal_plan.shopping_items}
    kept = [s for s in meal_plan.shopping_items if s.source == ShoppingItemSource.menu]
    imported = [
        ShoppingItem(
            user_id=user_id,
            position=i,
            name=s.name,
            amount=dec(s.amount),
            unit=s.unit,
            section=s.section,
            note=s.note,
            pantry=s.pantry,
            checked=previous.get((s.name, s.unit), False),
            source=ShoppingItemSource.manual,
        )
        for i, s in enumerate(pkg.shopping_list)
    ]
    for offset, item in enumerate(kept, start=len(imported)):
        item.position = offset
    meal_plan.shopping_items = imported + kept
    db.flush()

    if preview.will_activate:
        db.execute(
            update(MealPlan)
            .where(MealPlan.user_id == user_id, MealPlan.id != meal_plan.id)
            .values(is_active=False)
        )
        db.flush()
        meal_plan.is_active = True
        db.flush()
    return meal_plan
