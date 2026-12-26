"""What a week's menu needs from the shop. Pure functions, no database."""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Portion:
    """One ingredient of one meal. amount is per serving."""

    name: str
    amount: Decimal
    unit: str
    pantry: bool
    servings: Decimal


@dataclass
class Need:
    name: str
    unit: str
    amount: Decimal
    pantry: bool


def same_name(name: str) -> str:
    """Names that differ only in case or spacing are the same item."""
    return " ".join(name.split()).casefold()


def add_up(portions: Iterable[Portion]) -> list[Need]:
    """Sum the portions, one line per item and unit, in the order they first appear.

    Different units are never converted: 140 g and 1 jar stay two lines.
    """
    needs: dict[tuple[str, str], Need] = {}
    for p in portions:
        key = (same_name(p.name), same_name(p.unit))
        need = needs.get(key)
        if need is None:
            need = needs[key] = Need(p.name, p.unit, Decimal(0), True)
        need.amount += p.amount * p.servings
        # Only a pantry item if every recipe treats it as one.
        need.pantry = need.pantry and p.pantry
    return list(needs.values())
