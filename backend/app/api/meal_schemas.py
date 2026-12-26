"""Request and response bodies of the meals endpoints."""

import uuid

from pydantic import BaseModel, Field

from app.api.schemas import ApiModel
from app.models.enums import ShoppingItemSource, Weekday
from app.packages.common import Name, PackageModel, Text
from app.packages.meals import DailyTargets, DayDef, PrepSessionDef, ShoppingItemDef


class MealPlanDef(PackageModel):
    """What the meal-plan editor saves. Recipes and the shopping list are edited on their own."""

    name: Name
    description: Text | None = None
    daily_targets: DailyTargets | None = None
    days: list[DayDef] = Field(default_factory=list, description="recipe is a recipe's key.")
    prep_sessions: list[PrepSessionDef] = Field(default_factory=list)
    notes: list[Text] = Field(default_factory=list)


class IngredientOut(ApiModel):
    name: str
    amount: float
    unit: str
    note: str | None
    pantry: bool
    shopping_item: str | None


class RecipeOut(ApiModel):
    id: uuid.UUID
    key: str
    name: str
    minutes: int
    servings: int
    kcal: float
    protein_g: float
    carbs_g: float
    fat_g: float
    ingredients: list[IngredientOut]
    steps: list[str]


class MenuMeal(BaseModel):
    day: Weekday
    slot: str
    recipe_id: uuid.UUID
    servings: float


class NeedOut(BaseModel):
    amount: float
    unit: str


class ShoppingItemPut(ShoppingItemDef):
    checked: bool = False


class ShoppingItemOut(ApiModel):
    id: uuid.UUID
    name: str
    amount: float | None
    unit: str | None
    section: str
    note: str | None
    pantry: bool
    checked: bool
    source: ShoppingItemSource
    needed: list[NeedOut] = Field(
        default_factory=list, description="What this week's menu uses of it, one entry per unit."
    )


class PrepStepOut(ApiModel):
    id: uuid.UUID
    text: str
    done: bool


class PrepStepPut(BaseModel):
    done: bool


class PrepSessionOut(ApiModel):
    id: uuid.UUID
    day: Weekday
    title: str
    minutes: int | None
    steps: list[PrepStepOut]


class MealPlanDetail(ApiModel):
    id: uuid.UUID
    key: str
    name: str
    description: str | None
    is_active: bool
    target_kcal: float | None
    target_protein_g: float | None
    target_carbs_g: float | None
    target_fat_g: float | None
    notes: list[str]
    menu: list[MenuMeal]
    recipes: list[RecipeOut] = Field(description="The recipes on the menu.")
    shopping: list[ShoppingItemOut]
    prep_sessions: list[PrepSessionOut]


class MealsOut(BaseModel):
    plan: MealPlanDetail | None = Field(description="The active meal plan, if there is one.")
