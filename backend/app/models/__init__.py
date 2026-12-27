"""All models, imported here so Alembic and the mapper registry see every table."""

from app.models.auth import AuthToken, User
from app.models.base import Base
from app.models.meals import (
    MealPlan,
    MenuEntry,
    PrepSession,
    PrepStep,
    Recipe,
    RecipeIngredient,
    ShoppingItem,
)
from app.models.training import (
    Exercise,
    Ladder,
    LadderStage,
    Note,
    PainEntry,
    Program,
    SessionReport,
    SetLog,
    Target,
    TemplateItem,
    TemplateItemAlternative,
    WorkoutSession,
    WorkoutTemplate,
)

__all__ = [
    "AuthToken",
    "Base",
    "Exercise",
    "Ladder",
    "LadderStage",
    "MealPlan",
    "MenuEntry",
    "Note",
    "PainEntry",
    "PrepSession",
    "PrepStep",
    "Program",
    "Recipe",
    "RecipeIngredient",
    "SessionReport",
    "SetLog",
    "ShoppingItem",
    "Target",
    "TemplateItem",
    "TemplateItemAlternative",
    "User",
    "WorkoutSession",
    "WorkoutTemplate",
]
