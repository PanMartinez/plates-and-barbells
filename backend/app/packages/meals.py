"""The meal-plan package, format version 2."""

from typing import Annotated, Literal

from pydantic import Field

from app.models.enums import Weekday
from app.packages.common import Key, Name, Number, PackageModel, Text

MEAL_FORMAT = "meal-plan"
MEAL_VERSION = 2

Unit = Annotated[
    str,
    Field(
        min_length=1,
        max_length=32,
        description="Free text, short and consistent: g, ml, pc, slice, can, jar...",
        examples=["g", "ml", "pc"],
    ),
]
Grams = Annotated[Number, Field(ge=0, le=10000)]


class Nutrition(PackageModel):
    """Per serving."""

    kcal: Grams
    protein_g: Grams
    carbs_g: Grams
    fat_g: Grams


class DailyTargets(PackageModel):
    kcal: Grams | None = None
    protein_g: Grams | None = None
    carbs_g: Grams | None = None
    fat_g: Grams | None = None


class IngredientDef(PackageModel):
    name: Name
    amount: Number = Field(gt=0, le=100000, description="Per serving of the recipe.")
    unit: Unit
    note: Text | None = None
    pantry: bool = Field(default=False, description="Normally already at home.")
    shopping_item: Name | None = Field(
        default=None,
        description="Name of the shopping_list item this is bought as, when the names or "
        "units differ (for example 'Rice' bought as 'Rice in bags'). Rebuilding the list "
        "from the menu adds it under this name if it is not listed.",
    )


class RecipeDef(PackageModel):
    id: Key
    name: Name
    minutes: int = Field(default=0, ge=0, le=1440)
    servings: int = Field(default=1, ge=1, le=50)
    nutrition: Nutrition
    ingredients: list[IngredientDef] = Field(default_factory=list)
    steps: list[Text] = Field(default_factory=list)


class MealDef(PackageModel):
    slot: Key = Field(examples=["breakfast", "lunch", "snack", "dinner"])
    recipe: Key = Field(description="Id of a recipe in this package.")
    servings: Number = Field(default=1, gt=0, le=20)


class DayDef(PackageModel):
    day: Weekday
    meals: list[MealDef] = Field(description="In the order they are eaten.")


class ShoppingItemDef(PackageModel):
    name: Name
    amount: Number | None = Field(default=None, gt=0, le=100000)
    unit: Unit | None = None
    section: Name = Field(default="Other", description="Store section, used for grouping.")
    note: Text | None = None
    pantry: bool = False


class PrepSessionDef(PackageModel):
    day: Weekday
    title: Text
    minutes: int | None = Field(default=None, ge=0, le=1440)
    steps: list[Text] = Field(min_length=1)


class MealPlanPackage(PackageModel):
    """A weekly menu: recipes, which recipe is eaten when, a shopping list and prep sessions."""

    format: Literal["meal-plan"]
    version: Literal[2]
    id: Key = Field(description="Stable id of the meal plan. Re-importing the same id updates it.")
    name: Name
    description: Text | None = None
    daily_targets: DailyTargets | None = None
    recipes: list[RecipeDef] = Field(default_factory=list)
    days: list[DayDef] = Field(default_factory=list)
    shopping_list: list[ShoppingItemDef] = Field(default_factory=list)
    prep_sessions: list[PrepSessionDef] = Field(default_factory=list)
    notes: list[Text] = Field(default_factory=list)
