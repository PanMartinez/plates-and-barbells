"""Meals: the menu, recipes, the shopping list and prep sessions.

Ticks and list edits are PUTs and DELETEs keyed by ids the client knows, so the offline queue
can replay them in a shop without signal.
"""

import uuid

from fastapi import APIRouter, Response
from sqlalchemy import select

from app.api.meal_schemas import (
    MealPlanDef,
    MealPlanDetail,
    MealsOut,
    PrepStepOut,
    PrepStepPut,
    RecipeOut,
    ShoppingItemPut,
)
from app.api.schemas import MealPlanOut
from app.auth.deps import CurrentUser, DbSession
from app.models import MealPlan, Recipe
from app.packages.meals import RecipeDef
from app.services import meals as svc

router = APIRouter(tags=["meals"])
NO_CONTENT = 204


@router.get("/meals", response_model=MealsOut)
def meals(user: CurrentUser, db: DbSession) -> MealsOut:
    """Everything the meals screens show, in one read, so it can be kept for offline use."""
    plan = svc.active_plan(db, user)
    return MealsOut(plan=svc.plan_detail(plan) if plan else None)


# --- Meal plans -------------------------------------------------------------------------------


@router.get("/meal-plans", response_model=list[MealPlanOut])
def list_meal_plans(user: CurrentUser, db: DbSession) -> list[MealPlan]:
    return list(
        db.scalars(
            select(MealPlan)
            .where(MealPlan.user_id == user.id)
            .order_by(MealPlan.is_active.desc(), MealPlan.name)
        )
    )


@router.post("/meal-plans", response_model=MealPlanDetail, status_code=201)
def create_meal_plan(body: MealPlanDef, user: CurrentUser, db: DbSession) -> MealPlanDetail:
    plan = svc.save_plan(db, user, None, body)
    db.commit()
    return _detail(db, user, plan.id)


@router.get("/meal-plans/{meal_plan_id}", response_model=MealPlanDetail)
def get_meal_plan(meal_plan_id: uuid.UUID, user: CurrentUser, db: DbSession) -> MealPlanDetail:
    return svc.plan_detail(svc.get_plan(db, user, meal_plan_id))


@router.put("/meal-plans/{meal_plan_id}", response_model=MealPlanDetail)
def update_meal_plan(
    meal_plan_id: uuid.UUID, body: MealPlanDef, user: CurrentUser, db: DbSession
) -> MealPlanDetail:
    """Save the menu, targets, prep sessions and notes. The shopping list is not touched."""
    svc.save_plan(db, user, svc.get_plan(db, user, meal_plan_id), body)
    db.commit()
    return _detail(db, user, meal_plan_id)


def _detail(db: DbSession, user: CurrentUser, plan_id: uuid.UUID) -> MealPlanDetail:
    db.expire_all()  # read back what was stored, in the stored order
    return svc.plan_detail(svc.get_plan(db, user, plan_id))


@router.post("/meal-plans/{meal_plan_id}/activate", response_model=MealPlanOut)
def activate_meal_plan(meal_plan_id: uuid.UUID, user: CurrentUser, db: DbSession) -> MealPlan:
    plan = svc.get_plan(db, user, meal_plan_id)
    svc.activate_plan(db, user, plan)
    db.commit()
    return plan


@router.delete("/meal-plans/{meal_plan_id}", status_code=NO_CONTENT)
def delete_meal_plan(meal_plan_id: uuid.UUID, user: CurrentUser, db: DbSession) -> Response:
    """Delete a plan that is not active, with its shopping list. Recipes are kept."""
    svc.delete_plan(db, svc.get_plan(db, user, meal_plan_id))
    db.commit()
    return Response(status_code=NO_CONTENT)


# --- Recipes ----------------------------------------------------------------------------------


@router.get("/recipes", response_model=list[RecipeOut])
def list_recipes(user: CurrentUser, db: DbSession) -> list[Recipe]:
    return svc.list_recipes(db, user)


@router.post("/recipes", response_model=RecipeOut, status_code=201)
def create_recipe(body: RecipeDef, user: CurrentUser, db: DbSession) -> Recipe:
    """Add a recipe. If its id is taken, it gets a free one."""
    recipe = svc.save_recipe(db, user, None, body)
    db.commit()
    return recipe


@router.put("/recipes/{recipe_id}", response_model=RecipeOut)
def update_recipe(
    recipe_id: uuid.UUID, body: RecipeDef, user: CurrentUser, db: DbSession
) -> Recipe:
    """Edit a recipe on every menu that uses it."""
    recipe = svc.save_recipe(db, user, svc.get_recipe(db, user, recipe_id), body)
    db.commit()
    return recipe


@router.delete("/recipes/{recipe_id}", status_code=NO_CONTENT)
def delete_recipe(recipe_id: uuid.UUID, user: CurrentUser, db: DbSession) -> Response:
    svc.delete_recipe(db, svc.get_recipe(db, user, recipe_id))
    db.commit()
    return Response(status_code=NO_CONTENT)


# --- Shopping list ----------------------------------------------------------------------------


@router.post("/meal-plans/{meal_plan_id}/shopping/rebuild", response_model=MealPlanDetail)
def rebuild_shopping(meal_plan_id: uuid.UUID, user: CurrentUser, db: DbSession) -> MealPlanDetail:
    """Rebuild from menu. Items added or edited by hand are kept as they are."""
    svc.rebuild(db, user, svc.get_plan(db, user, meal_plan_id))
    db.commit()
    return _detail(db, user, meal_plan_id)


@router.put("/meal-plans/{meal_plan_id}/shopping/{item_id}", status_code=NO_CONTENT)
def put_shopping_item(
    meal_plan_id: uuid.UUID,
    item_id: uuid.UUID,
    body: ShoppingItemPut,
    user: CurrentUser,
    db: DbSession,
) -> Response:
    svc.put_item(db, user, svc.get_plan(db, user, meal_plan_id), item_id, body)
    db.commit()
    return Response(status_code=NO_CONTENT)


@router.delete("/meal-plans/{meal_plan_id}/shopping/{item_id}", status_code=NO_CONTENT)
def delete_shopping_item(
    meal_plan_id: uuid.UUID, item_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> Response:
    """Remove an item. Removing one that is already gone is fine."""
    plan = svc.get_plan(db, user, meal_plan_id)
    plan.shopping_items = [i for i in plan.shopping_items if i.id != item_id]
    db.commit()
    return Response(status_code=NO_CONTENT)


@router.delete("/meal-plans/{meal_plan_id}/shopping-ticks", status_code=NO_CONTENT)
def clear_shopping_ticks(meal_plan_id: uuid.UUID, user: CurrentUser, db: DbSession) -> Response:
    """Untick everything, for a new week."""
    svc.clear_ticks(svc.get_plan(db, user, meal_plan_id))
    db.commit()
    return Response(status_code=NO_CONTENT)


# --- Prep -------------------------------------------------------------------------------------


@router.put("/meal-plans/{meal_plan_id}/prep-steps/{step_id}", response_model=PrepStepOut)
def put_prep_step(
    meal_plan_id: uuid.UUID,
    step_id: uuid.UUID,
    body: PrepStepPut,
    user: CurrentUser,
    db: DbSession,
) -> object:
    step = svc.set_step(svc.get_plan(db, user, meal_plan_id), step_id, body.done)
    db.commit()
    return step


@router.delete("/meal-plans/{meal_plan_id}/prep-ticks/{prep_id}", status_code=NO_CONTENT)
def clear_prep_ticks(
    meal_plan_id: uuid.UUID, prep_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> Response:
    svc.clear_prep(svc.get_plan(db, user, meal_plan_id), prep_id)
    db.commit()
    return Response(status_code=NO_CONTENT)
