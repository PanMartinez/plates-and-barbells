"""Meal plans, recipes and the shopping list."""

import uuid
from decimal import Decimal

from sqlalchemy import exists, select, update
from sqlalchemy.orm import Session, selectinload

from app.api.meal_schemas import (
    MealPlanDef,
    MealPlanDetail,
    MenuMeal,
    NeedOut,
    RecipeOut,
    ShoppingItemOut,
    ShoppingItemPut,
)
from app.domain.shopping import Need, Portion, add_up, same_name
from app.importers.meals import dec, recipe_ingredients, recipe_values, write_plan
from app.models import (
    MealPlan,
    MenuEntry,
    PrepSession,
    PrepStep,
    Recipe,
    ShoppingItem,
    User,
)
from app.models.enums import ShoppingItemSource
from app.packages.common import slugify
from app.packages.meals import RecipeDef
from app.services.common import ConflictError, NotFoundError

# --- Meal plans -------------------------------------------------------------------------------


def get_plan(db: Session, user: User, plan_id: uuid.UUID) -> MealPlan:
    plan = db.scalar(
        select(MealPlan)
        .where(MealPlan.id == plan_id, MealPlan.user_id == user.id)
        .options(
            selectinload(MealPlan.menu)
            .selectinload(MenuEntry.recipe)
            .selectinload(Recipe.ingredients),
            selectinload(MealPlan.shopping_items),
            selectinload(MealPlan.prep_sessions).selectinload(PrepSession.steps),
        )
    )
    if plan is None:
        raise NotFoundError("meal plan")
    return plan


def active_plan(db: Session, user: User) -> MealPlan | None:
    plan_id = db.scalar(select(MealPlan.id).where(MealPlan.user_id == user.id, MealPlan.is_active))
    return get_plan(db, user, plan_id) if plan_id else None


def menu_needs(plan: MealPlan) -> list[Need]:
    return add_up(
        Portion(
            name=i.shopping_item or i.name,
            amount=i.amount,
            unit=i.unit,
            pantry=i.pantry,
            servings=entry.servings,
        )
        for entry in plan.menu
        for i in entry.recipe.ingredients
    )


def shopping_out(plan: MealPlan) -> list[ShoppingItemOut]:
    by_name: dict[str, list[NeedOut]] = {}
    for need in menu_needs(plan):
        by_name.setdefault(same_name(need.name), []).append(
            NeedOut(amount=float(need.amount), unit=need.unit)
        )
    out = []
    for item in plan.shopping_items:
        row = ShoppingItemOut.model_validate(item)
        row.needed = by_name.get(same_name(item.name), [])
        out.append(row)
    return out


def plan_detail(plan: MealPlan) -> MealPlanDetail:
    recipes = {entry.recipe_id: entry.recipe for entry in plan.menu}
    return MealPlanDetail(
        id=plan.id,
        key=plan.key,
        name=plan.name,
        description=plan.description,
        is_active=plan.is_active,
        target_kcal=plan.target_kcal,
        target_protein_g=plan.target_protein_g,
        target_carbs_g=plan.target_carbs_g,
        target_fat_g=plan.target_fat_g,
        notes=plan.notes,
        menu=[
            MenuMeal(day=e.day, slot=e.slot, recipe_id=e.recipe_id, servings=e.servings)
            for e in plan.menu
        ],
        recipes=[RecipeOut.model_validate(r) for r in recipes.values()],
        shopping=shopping_out(plan),
        prep_sessions=plan.prep_sessions,
    )


def save_plan(db: Session, user: User, plan: MealPlan | None, body: MealPlanDef) -> MealPlan:
    """Create a plan, or replace everything but the shopping list of an existing one."""
    wanted = {m.recipe for d in body.days for m in d.meals}
    recipes = {
        r.key: r
        for r in db.scalars(select(Recipe).where(Recipe.user_id == user.id, Recipe.key.in_(wanted)))
    }
    if missing := sorted(wanted - recipes.keys()):
        raise ConflictError(f"No such recipe: {', '.join(missing)}. It may have been deleted.")
    if len({d.day for d in body.days}) != len(body.days):
        raise ConflictError("The same day is listed twice.")
    if plan is None:
        taken = set(db.scalars(select(MealPlan.key).where(MealPlan.user_id == user.id)))
        has_active = db.scalar(
            select(exists().where(MealPlan.user_id == user.id, MealPlan.is_active))
        )
        plan = MealPlan(
            user_id=user.id, key=_free_key(slugify(body.name), taken), is_active=not has_active
        )
        db.add(plan)
    plan.name = body.name
    write_plan(plan, body, recipes)
    db.flush()
    return plan


def _free_key(base: str, taken: set[str]) -> str:
    key, n = base, 1
    while key in taken:
        n += 1
        key = f"{base[:58]}_{n}"
    return key


def activate_plan(db: Session, user: User, plan: MealPlan) -> None:
    db.execute(
        update(MealPlan)
        .where(MealPlan.user_id == user.id, MealPlan.id != plan.id)
        .values(is_active=False)
    )
    plan.is_active = True


def delete_plan(db: Session, plan: MealPlan) -> None:
    if plan.is_active:
        raise ConflictError("This is the active meal plan. Activate another one first.")
    db.delete(plan)


# --- Recipes ----------------------------------------------------------------------------------


def list_recipes(db: Session, user: User) -> list[Recipe]:
    return list(
        db.scalars(
            select(Recipe)
            .where(Recipe.user_id == user.id)
            .options(selectinload(Recipe.ingredients))
            .order_by(Recipe.name)
        )
    )


def get_recipe(db: Session, user: User, recipe_id: uuid.UUID) -> Recipe:
    recipe = db.get(Recipe, recipe_id)
    if recipe is None or recipe.user_id != user.id:
        raise NotFoundError("recipe")
    return recipe


def save_recipe(db: Session, user: User, recipe: Recipe | None, body: RecipeDef) -> Recipe:
    """Create or edit a recipe. The id of an existing recipe never changes."""
    others = [r for r in list_recipes(db, user) if recipe is None or r.id != recipe.id]
    if any(same_name(r.name) == same_name(body.name) for r in others):
        raise ConflictError(f"A recipe named '{body.name}' already exists. Use another name.")
    if recipe is None:
        recipe = Recipe(user_id=user.id, key=_free_key(body.id, {r.key for r in others}))
        db.add(recipe)
    for name, value in recipe_values(body).items():
        setattr(recipe, name, value)
    recipe.ingredients = recipe_ingredients(user.id, body)
    db.flush()
    return recipe


def delete_recipe(db: Session, recipe: Recipe) -> None:
    plans = db.scalars(
        select(MealPlan.name)
        .where(MealPlan.id.in_(select(MenuEntry.meal_plan_id).filter_by(recipe_id=recipe.id)))
        .order_by(MealPlan.name)
    ).all()
    if plans:
        raise ConflictError(f"This recipe is on the menu of: {', '.join(plans)}. Remove it first.")
    db.delete(recipe)


# --- Shopping list ----------------------------------------------------------------------------


def _key(name: str, unit: str | None) -> tuple[str, str]:
    return same_name(name), same_name(unit or "")


def put_item(
    db: Session, user: User, plan: MealPlan, item_id: uuid.UUID, body: ShoppingItemPut
) -> ShoppingItem:
    item = db.get(ShoppingItem, item_id)
    if item is not None and (item.user_id != user.id or item.meal_plan_id != plan.id):
        raise NotFoundError("shopping item")
    if any(
        _key(i.name, i.unit) == _key(body.name, body.unit)
        for i in plan.shopping_items
        if i.id != item_id
    ):
        raise ConflictError(f"'{body.name}' is already on the list.")
    values = body.model_dump() | {"amount": dec(body.amount)}
    if item is None:
        position = max((i.position for i in plan.shopping_items), default=-1) + 1
        item = ShoppingItem(
            id=item_id, user_id=user.id, position=position, source=ShoppingItemSource.manual
        )
        plan.shopping_items.append(item)
    elif any(getattr(item, k) != v for k, v in values.items() if k != "checked"):
        # Edited by hand, so it is the user's item now and a rebuild keeps it.
        item.source = ShoppingItemSource.manual
    for name, value in values.items():
        setattr(item, name, value)
    db.flush()
    return item


def rebuild(db: Session, user: User, plan: MealPlan) -> None:
    """Replace the items that came from the menu by what the menu needs now.

    Items added or edited by hand are never touched. An ingredient bought as one of them is not
    listed again, whatever its unit: the list shows what the menu needs next to that item.
    """
    by_hand = [i for i in plan.shopping_items if i.source == ShoppingItemSource.manual]
    from_menu = [i for i in plan.shopping_items if i.source == ShoppingItemSource.menu]
    covered = {same_name(i.name) for i in by_hand}
    old = {_key(i.name, i.unit): i for i in from_menu}
    needs = [n for n in menu_needs(plan) if same_name(n.name) not in covered]

    sections = _known_sections(db, user)
    items = []
    for need in needs:
        item = old.get(_key(need.name, need.unit))
        if item is None:
            section = "Pantry" if need.pantry else "Other"
            item = ShoppingItem(
                user_id=user.id,
                unit=need.unit,
                section=sections.get(same_name(need.name), section),
                source=ShoppingItemSource.menu,
                checked=False,
            )
        elif need.amount > (item.amount or Decimal(0)):
            item.checked = False  # more is needed than was bought
        item.name, item.amount, item.pantry = need.name, need.amount, need.pantry
        items.append(item)
    plan.shopping_items = by_hand + items
    for position, item in enumerate(plan.shopping_items):
        item.position = position
    db.flush()


def _known_sections(db: Session, user: User) -> dict[str, str]:
    """Where each item was found before, on any of the user's lists."""
    rows = db.execute(
        select(ShoppingItem.name, ShoppingItem.section)
        .where(ShoppingItem.user_id == user.id)
        .order_by(ShoppingItem.updated_at)
    )
    return {same_name(row.name): row.section for row in rows}


def clear_ticks(plan: MealPlan) -> None:
    for item in plan.shopping_items:
        item.checked = False


# --- Prep -------------------------------------------------------------------------------------


def set_step(plan: MealPlan, step_id: uuid.UUID, done: bool) -> PrepStep:
    for prep in plan.prep_sessions:
        for step in prep.steps:
            if step.id == step_id:
                step.done = done
                return step
    raise NotFoundError("prep step")


def clear_prep(plan: MealPlan, prep_id: uuid.UUID) -> None:
    for prep in plan.prep_sessions:
        if prep.id == prep_id:
            for step in prep.steps:
                step.done = False
            return
    raise NotFoundError("prep session")
