"""Meals module: recipe library, weekly menu, shopping list and prep sessions."""

import uuid
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Owned, str_enum
from app.models.enums import ShoppingItemSource, Weekday

AMOUNT = Numeric(10, 3)
NUTRIENT = Numeric(7, 1)


class Recipe(Owned, Base):
    """An entry in the user's recipe library. Nutrition is per serving."""

    __tablename__ = "recipes"
    __table_args__ = (UniqueConstraint("user_id", "key"),)

    key: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(200))
    minutes: Mapped[int] = mapped_column(Integer, default=0)
    servings: Mapped[int] = mapped_column(Integer, default=1)
    kcal: Mapped[Decimal] = mapped_column(NUTRIENT, default=Decimal(0))
    protein_g: Mapped[Decimal] = mapped_column(NUTRIENT, default=Decimal(0))
    carbs_g: Mapped[Decimal] = mapped_column(NUTRIENT, default=Decimal(0))
    fat_g: Mapped[Decimal] = mapped_column(NUTRIENT, default=Decimal(0))
    steps: Mapped[list[str]] = mapped_column(JSONB, default=list)

    ingredients: Mapped[list["RecipeIngredient"]] = relationship(
        back_populates="recipe",
        cascade="all, delete-orphan",
        order_by="RecipeIngredient.position",
    )


class RecipeIngredient(Owned, Base):
    __tablename__ = "recipe_ingredients"

    recipe_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("recipes.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer, default=0)
    name: Mapped[str] = mapped_column(String(200))
    amount: Mapped[Decimal] = mapped_column(AMOUNT)
    unit: Mapped[str] = mapped_column(String(32))
    note: Mapped[str | None] = mapped_column(Text)
    pantry: Mapped[bool] = mapped_column(Boolean, default=False)
    # Name of the shopping-list item this ingredient is bought as, when it differs.
    shopping_item: Mapped[str | None] = mapped_column(String(200))

    recipe: Mapped[Recipe] = relationship(back_populates="ingredients")


class MealPlan(Owned, Base):
    __tablename__ = "meal_plans"
    __table_args__ = (
        UniqueConstraint("user_id", "key"),
        Index(
            "uq_meal_plans_one_active_per_user",
            "user_id",
            unique=True,
            postgresql_where=text("is_active"),
        ),
    )

    key: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    target_kcal: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    target_protein_g: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    target_carbs_g: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    target_fat_g: Mapped[Decimal | None] = mapped_column(NUTRIENT)
    notes: Mapped[list[str]] = mapped_column(JSONB, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)

    menu: Mapped[list["MenuEntry"]] = relationship(
        back_populates="meal_plan", cascade="all, delete-orphan", order_by="MenuEntry.position"
    )
    shopping_items: Mapped[list["ShoppingItem"]] = relationship(
        back_populates="meal_plan",
        cascade="all, delete-orphan",
        order_by="ShoppingItem.position",
    )
    prep_sessions: Mapped[list["PrepSession"]] = relationship(
        back_populates="meal_plan",
        cascade="all, delete-orphan",
        order_by="PrepSession.position",
    )


class MenuEntry(Owned, Base):
    """One recipe in one meal slot of one weekday. position orders a day's meals."""

    __tablename__ = "menu_entries"

    meal_plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("meal_plans.id", ondelete="CASCADE"), index=True
    )
    day: Mapped[Weekday] = mapped_column(str_enum(Weekday, "weekday"))
    slot: Mapped[str] = mapped_column(String(32))
    position: Mapped[int] = mapped_column(Integer, default=0)
    recipe_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("recipes.id", ondelete="RESTRICT"))
    servings: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal(1))

    meal_plan: Mapped[MealPlan] = relationship(back_populates="menu")
    recipe: Mapped[Recipe] = relationship()


class ShoppingItem(Owned, Base):
    __tablename__ = "shopping_items"

    meal_plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("meal_plans.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer, default=0)
    name: Mapped[str] = mapped_column(String(200))
    amount: Mapped[Decimal | None] = mapped_column(AMOUNT)
    unit: Mapped[str | None] = mapped_column(String(32))
    section: Mapped[str] = mapped_column(String(64), default="Other")
    note: Mapped[str | None] = mapped_column(Text)
    pantry: Mapped[bool] = mapped_column(Boolean, default=False)
    checked: Mapped[bool] = mapped_column(Boolean, default=False)
    # manual items survive "rebuild from menu"; menu items are regenerated by it.
    source: Mapped[ShoppingItemSource] = mapped_column(
        str_enum(ShoppingItemSource, "shopping_item_source"), default=ShoppingItemSource.manual
    )

    meal_plan: Mapped[MealPlan] = relationship(back_populates="shopping_items")


class PrepSession(Owned, Base):
    __tablename__ = "prep_sessions"

    meal_plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("meal_plans.id", ondelete="CASCADE"), index=True
    )
    day: Mapped[Weekday] = mapped_column(str_enum(Weekday, "weekday"))
    title: Mapped[str] = mapped_column(String(300))
    minutes: Mapped[int | None] = mapped_column(Integer)
    position: Mapped[int] = mapped_column(Integer, default=0)

    meal_plan: Mapped[MealPlan] = relationship(back_populates="prep_sessions")
    steps: Mapped[list["PrepStep"]] = relationship(
        back_populates="prep_session",
        cascade="all, delete-orphan",
        order_by="PrepStep.position",
    )


class PrepStep(Owned, Base):
    __tablename__ = "prep_steps"

    prep_session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("prep_sessions.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer, default=0)
    text: Mapped[str] = mapped_column(Text)
    done: Mapped[bool] = mapped_column(Boolean, default=False)

    prep_session: Mapped[PrepSession] = relationship(back_populates="steps")
