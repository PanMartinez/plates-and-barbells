"""Adding up a week's ingredients."""

from decimal import Decimal

from app.domain.shopping import Portion, add_up


def portion(name: str, amount: str, unit: str = "g", servings: str = "1", pantry: bool = False):  # type: ignore[no-untyped-def]
    return Portion(name, Decimal(amount), unit, pantry, Decimal(servings))


def test_same_item_and_unit_are_merged_whatever_the_case() -> None:
    needs = add_up([portion("Rolled oats", "70"), portion("rolled  Oats", "35.5", servings="2")])
    assert [(n.name, n.amount, n.unit) for n in needs] == [("Rolled oats", Decimal("141.0"), "g")]


def test_units_are_never_converted() -> None:
    needs = add_up([portion("Peanut butter", "20"), portion("Peanut butter", "1", "jar")])
    assert [(n.amount, n.unit) for n in needs] == [(20, "g"), (1, "jar")]


def test_pantry_only_when_every_recipe_says_so() -> None:
    needs = add_up(
        [
            portion("Oil", "5", "ml", pantry=True),
            portion("Oil", "5", "ml"),
            portion("Salt", "1", "pinch", pantry=True),
        ]
    )
    assert [n.pantry for n in needs] == [False, True]


def test_nothing_on_the_menu() -> None:
    assert add_up([]) == []
