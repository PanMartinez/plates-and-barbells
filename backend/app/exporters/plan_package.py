"""Export a program or a meal plan as a plan package in the current format version."""

import json
import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.exporters.base import ExportFile, ExportNotFoundError
from app.models import (
    Exercise,
    Ladder,
    MealPlan,
    MenuEntry,
    PrepSession,
    Program,
    Recipe,
    TemplateItem,
    WorkoutTemplate,
)
from app.models.enums import ShoppingItemSource, Weekday
from app.packages.meals import (
    MEAL_VERSION,
    DailyTargets,
    DayDef,
    IngredientDef,
    MealDef,
    MealPlanPackage,
    Nutrition,
    PrepSessionDef,
    RecipeDef,
    ShoppingItemDef,
)
from app.packages.training import (
    TRAINING_VERSION,
    ExerciseDef,
    ItemDef,
    LadderDef,
    LadderStageDef,
    TrainingPlanPackage,
    TrainingRules,
    WarmupItem,
    WorkoutDef,
)


def _num(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


def package_json(package: TrainingPlanPackage | MealPlanPackage) -> bytes:
    data = package.model_dump(mode="json", exclude_none=True)
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode()


# --- Training ---------------------------------------------------------------------------------


def _exercise_def(e: Exercise) -> ExerciseDef:
    return ExerciseDef(
        id=e.key,
        name=e.name,
        muscle_group=e.muscle_group,
        equipment=e.equipment,
        tracking=e.tracking,
        unilateral=e.unilateral,
        increment=float(e.increment),
        loadable=e.loadable,
        note=e.note,
        garmin_category=e.garmin_category,
        garmin_name=e.garmin_name,
    )


def build_training_package(
    db: Session, user_id: uuid.UUID, program_id: uuid.UUID
) -> TrainingPlanPackage:
    program = db.scalar(
        select(Program)
        .where(Program.id == program_id, Program.user_id == user_id)
        .options(
            selectinload(Program.ladders).selectinload(Ladder.stages),
            selectinload(Program.templates)
            .selectinload(WorkoutTemplate.items)
            .selectinload(TemplateItem.alternatives),
        )
    )
    if program is None:
        raise ExportNotFoundError("program")

    # Exercises in order of first use, which keeps an imported file's order on export.
    ids: list[uuid.UUID] = []

    def use(exercise_id: uuid.UUID | None) -> None:
        if exercise_id is not None and exercise_id not in ids:
            ids.append(exercise_id)

    for ladder in program.ladders:
        for stage in ladder.stages:
            use(stage.exercise_id)
    for template in program.templates:
        for item in template.items:
            use(item.exercise_id)
            for alt in item.alternatives:
                use(alt.exercise_id)
    library = {e.id: e for e in db.scalars(select(Exercise).where(Exercise.id.in_(ids)))}
    ladder_keys = {lad.id: lad.key for lad in program.ladders}

    workouts = []
    for template in program.templates:
        items = [
            ItemDef(
                exercise=library[i.exercise_id].key if i.exercise_id else None,
                ladder=ladder_keys[i.ladder_id] if i.ladder_id else None,
                sets=i.sets,
                reps=(i.rep_min, i.rep_max)
                if i.rep_min is not None and i.rep_max is not None
                else None,
                seconds=i.seconds,
                rest_seconds=i.rest_seconds,
                rir=i.target_rir,
                per_side=i.per_side,
                alternatives=[library[a.exercise_id].key for a in i.alternatives],
                note=i.note,
            )
            for i in template.items
        ]
        workout = WorkoutDef(
            id=template.key,
            name=template.name,
            weekday=template.weekday,
            optional=template.optional,
            items=items,
        )
        actual = [i.key for i in template.items]
        if workout.item_keys() != actual:
            for item, key in zip(workout.items, actual, strict=True):
                item.id = key
        workouts.append(workout)

    return TrainingPlanPackage(
        format="training-plan",
        version=TRAINING_VERSION,
        id=program.key,
        name=program.name,
        description=program.description,
        start_date=program.start_date,
        weeks=program.weeks,
        units=program.units,
        rules=TrainingRules.model_validate(program.rules),
        warmup=[WarmupItem.model_validate(w) for w in program.warmup],
        exercises=[_exercise_def(library[i]) for i in ids],
        ladders=[
            LadderDef(
                id=lad.key,
                name=lad.name,
                advance=lad.advance,
                note=lad.note,
                stages=[
                    LadderStageDef(
                        stage=s.stage,
                        earliest_week=s.earliest_week,
                        exercise=library[s.exercise_id].key,
                        optional=s.optional,
                        note=s.note,
                    )
                    for s in lad.stages
                ],
            )
            for lad in program.ladders
        ],
        workouts=workouts,
    )


class TrainingPlanExporter:
    name = "training-plan"
    media_type = "application/json"

    def export(self, db: Session, user_id: uuid.UUID, **params: Any) -> ExportFile:
        package = build_training_package(db, user_id, params["program_id"])
        return ExportFile(
            f"{package.id}.training-plan.json", self.media_type, package_json(package)
        )


# --- Meals ------------------------------------------------------------------------------------


def build_meal_package(db: Session, user_id: uuid.UUID, meal_plan_id: uuid.UUID) -> MealPlanPackage:
    plan = db.scalar(
        select(MealPlan)
        .where(MealPlan.id == meal_plan_id, MealPlan.user_id == user_id)
        .options(
            selectinload(MealPlan.menu)
            .selectinload(MenuEntry.recipe)
            .selectinload(Recipe.ingredients),
            selectinload(MealPlan.shopping_items),
            selectinload(MealPlan.prep_sessions).selectinload(PrepSession.steps),
        )
    )
    if plan is None:
        raise ExportNotFoundError("meal plan")

    # Recipes used by the menu, in library order (the order they were imported or created).
    used = {entry.recipe_id: entry.recipe for entry in plan.menu}
    recipes = {r.id: r for r in sorted(used.values(), key=lambda r: (r.created_at, r.key))}

    days = []
    for weekday in Weekday:
        meals = [
            MealDef(slot=e.slot, recipe=e.recipe.key, servings=float(e.servings))
            for e in plan.menu
            if e.day == weekday
        ]
        if meals:
            days.append(DayDef(day=weekday, meals=meals))

    has_targets = any(
        v is not None
        for v in (plan.target_kcal, plan.target_protein_g, plan.target_carbs_g, plan.target_fat_g)
    )
    return MealPlanPackage(
        format="meal-plan",
        version=MEAL_VERSION,
        id=plan.key,
        name=plan.name,
        description=plan.description,
        daily_targets=DailyTargets(
            kcal=_num(plan.target_kcal),
            protein_g=_num(plan.target_protein_g),
            carbs_g=_num(plan.target_carbs_g),
            fat_g=_num(plan.target_fat_g),
        )
        if has_targets
        else None,
        recipes=[
            RecipeDef(
                id=r.key,
                name=r.name,
                minutes=r.minutes,
                servings=r.servings,
                nutrition=Nutrition(
                    kcal=float(r.kcal),
                    protein_g=float(r.protein_g),
                    carbs_g=float(r.carbs_g),
                    fat_g=float(r.fat_g),
                ),
                ingredients=[
                    IngredientDef(
                        name=i.name,
                        amount=float(i.amount),
                        unit=i.unit,
                        note=i.note,
                        pantry=i.pantry,
                        shopping_item=i.shopping_item,
                    )
                    for i in r.ingredients
                ],
                steps=list(r.steps),
            )
            for r in recipes.values()
        ],
        days=days,
        shopping_list=[
            ShoppingItemDef(
                name=s.name,
                amount=_num(s.amount),
                unit=s.unit,
                section=s.section,
                note=s.note,
                pantry=s.pantry,
            )
            for s in plan.shopping_items
            if s.source == ShoppingItemSource.manual
        ],
        prep_sessions=[
            PrepSessionDef(
                day=p.day, title=p.title, minutes=p.minutes, steps=[s.text for s in p.steps]
            )
            for p in plan.prep_sessions
        ],
        notes=list(plan.notes),
    )


class MealPlanExporter:
    name = "meal-plan"
    media_type = "application/json"

    def export(self, db: Session, user_id: uuid.UUID, **params: Any) -> ExportFile:
        package = build_meal_package(db, user_id, params["meal_plan_id"])
        return ExportFile(f"{package.id}.meal-plan.json", self.media_type, package_json(package))
