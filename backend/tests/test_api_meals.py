"""Meals over HTTP: the menu, recipes, the shopping list and prep sessions."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.models import User


class Api:
    def __init__(self, client: TestClient, auth: dict[str, str]) -> None:
        self.client, self.auth = client, auth

    def __call__(self, method: str, path: str, body: Any = None, expect: int = 200) -> Any:
        response = self.client.request(method, path, json=body, headers=self.auth)
        assert response.status_code == expect, response.text
        return response.json() if response.content else None

    def plan(self) -> Any:
        return self("GET", "/meals")["plan"]

    def items(self) -> dict[str, Any]:
        return {i["name"]: i for i in self.plan()["shopping"]}

    def put_item(self, item: Any, expect: int = 204, **changes: Any) -> Any:
        body = {k: v for k, v in item.items() if k not in ("id", "source", "needed")} | changes
        path = f"/meal-plans/{self.plan()['id']}/shopping/{item['id']}"
        return self("PUT", path, body, expect)

    def rebuild(self) -> None:
        self("POST", f"/meal-plans/{self.plan()['id']}/shopping/rebuild")


@pytest.fixture
def api(client: TestClient, auth: dict[str, str]) -> Api:
    return Api(client, auth)


@pytest.fixture
def imported(api: Api, meal_v2: Any) -> Api:
    api("POST", "/packages/import", meal_v2)
    return api


def recipe(**changes: Any) -> dict[str, Any]:
    return {
        "id": "omelette",
        "name": "Omelette",
        "minutes": 10,
        "servings": 1,
        "nutrition": {"kcal": 400, "protein_g": 30, "carbs_g": 5, "fat_g": 28},
        "ingredients": [{"name": "Eggs", "amount": 3, "unit": "pc"}],
        "steps": ["Beat.", "Fry."],
    } | changes


def plan_def(**changes: Any) -> dict[str, Any]:
    meals = [{"slot": "breakfast", "recipe": "omelette"}]
    return {"name": "My week", "days": [{"day": "mon", "meals": meals}]} | changes


def item(name: str, amount: float | None = None, unit: str | None = None) -> dict[str, Any]:
    new = {"id": str(uuid.uuid4()), "name": name, "amount": amount, "unit": unit}
    return new | {"section": "Other", "note": None, "pantry": False, "checked": False}


def test_nothing_yet(api: Api) -> None:
    assert api.plan() is None


def test_the_day_in_order_with_recipes(imported: Api) -> None:
    plan = imported.plan()
    monday = [m for m in plan["menu"] if m["day"] == "mon"]
    assert [m["slot"] for m in monday] == ["breakfast", "lunch", "snack", "dinner", "sweet"]
    recipes = {r["id"]: r for r in plan["recipes"]}
    assert recipes[monday[0]["recipe_id"]]["steps"][0].startswith("Pour 150 ml")
    assert plan["target_kcal"] == 2650


# --- Shopping list ----------------------------------------------------------------------------


def test_the_imported_list_shows_what_the_real_menu_uses(imported: Api) -> None:
    items = imported.items()
    assert items["Natural skyr (skyr naturalny)"]["needed"] == [{"amount": 2100.0, "unit": "g"}]
    # Bought as a jar, used in grams.
    assert items["Peanut butter, 100% peanuts"]["needed"][0]["unit"] == "g"


def test_rebuild_keeps_hand_items_and_repeats_nothing(imported: Api) -> None:
    before = imported.items()
    imported.rebuild()
    after = imported.items()
    by_hand = {n: i for n, i in after.items() if i["source"] == "manual"}
    assert by_hand == before
    imported.rebuild()
    assert imported.items() == after


def test_an_item_taken_off_comes_back_with_a_rebuild_in_its_section(imported: Api) -> None:
    skyr = imported.items()["Natural skyr (skyr naturalny)"]
    path = f"/meal-plans/{imported.plan()['id']}/shopping/{skyr['id']}"
    imported("DELETE", path, expect=204)
    imported("DELETE", path, expect=204)  # a replay
    assert skyr["name"] not in imported.items()
    imported.rebuild()
    back = imported.items()[skyr["name"]]
    assert (back["amount"], back["unit"], back["source"]) == (2100, "g", "menu")


def test_export_still_imports_after_the_list_was_edited(imported: Api) -> None:
    skyr = imported.items()["Natural skyr (skyr naturalny)"]
    plan_id = imported.plan()["id"]
    imported("DELETE", f"/meal-plans/{plan_id}/shopping/{skyr['id']}", expect=204)
    package = imported("GET", f"/meal-plans/{plan_id}/export")
    report = imported("POST", "/packages/validate", package)
    assert report["valid"] and report["warnings"]


@pytest.fixture
def small(api: Api) -> Api:
    api("POST", "/recipes", recipe(), 201)
    api("POST", "/meal-plans", plan_def(), 201)
    return api


def save_menu(api: Api, servings: float) -> None:
    meals = [{"slot": "lunch", "recipe": "omelette", "servings": servings}]
    api("PUT", f"/meal-plans/{api.plan()['id']}", plan_def(days=[{"day": "tue", "meals": meals}]))


def test_ticks_survive_a_rebuild_unless_more_is_needed(small: Api) -> None:
    small.rebuild()
    eggs = small.items()["Eggs"]
    assert (eggs["amount"], eggs["checked"]) == (3, False)
    small.put_item(eggs, checked=True)
    small.rebuild()
    assert small.items()["Eggs"] == eggs | {"checked": True}  # same id, still from the menu
    save_menu(small, 2)
    small.rebuild()
    assert small.items()["Eggs"] == eggs | {
        "amount": 6,
        "needed": [{"amount": 6, "unit": "pc"}],
    }


def test_an_edited_menu_item_becomes_the_users(small: Api) -> None:
    small.rebuild()
    small.put_item(small.items()["Eggs"], amount=10)
    small.rebuild()
    eggs = small.items()["Eggs"]
    assert (eggs["amount"], eggs["source"]) == (10, "manual")
    assert eggs["needed"] == [{"amount": 3, "unit": "pc"}]


def test_items_no_longer_on_the_menu_leave_but_hand_items_stay(small: Api) -> None:
    small.rebuild()
    small.put_item(item("Coffee"))
    small("PUT", f"/meal-plans/{small.plan()['id']}", plan_def(days=[]))
    assert set(small.items()) == {"Eggs", "Coffee"}  # only a rebuild changes the list
    small.rebuild()
    assert set(small.items()) == {"Coffee"}


def test_add_twice_is_one_item_and_a_same_name_is_refused(small: Api) -> None:
    coffee = item("Coffee", 250, "g")
    small.put_item(coffee)
    small.put_item(coffee)
    assert len(small.items()) == 1
    detail = small.put_item(item("coffee", 1, "g"), expect=409)["detail"]
    assert detail == "'coffee' is already on the list."
    small.put_item(item("Coffee", 1, "bag"))  # another unit is another line


def test_clear_ticks_for_a_new_week(small: Api) -> None:
    small.put_item(item("Coffee"), checked=True)
    small("DELETE", f"/meal-plans/{small.plan()['id']}/shopping-ticks", expect=204)
    assert not small.items()["Coffee"]["checked"]


# --- Recipes ----------------------------------------------------------------------------------


def test_recipe_create_edit_and_delete(api: Api) -> None:
    created = api("POST", "/recipes", recipe(), 201)
    # The id is taken: it gets another. The name must be new, imports match by name.
    copy = api("POST", "/recipes", recipe(name="Omelette (copy)"), 201)
    assert (created["key"], copy["key"]) == ("omelette", "omelette_2")
    api("POST", "/recipes", recipe(name="OMELETTE"), 409)
    edited = api("PUT", f"/recipes/{copy['id']}", recipe(name="Big omelette", steps=["Fry."]))
    assert (edited["key"], edited["name"], edited["steps"]) == (
        "omelette_2",
        "Big omelette",
        ["Fry."],
    )
    api("DELETE", f"/recipes/{copy['id']}", expect=204)
    assert [r["name"] for r in api("GET", "/recipes")] == ["Omelette"]


def test_a_recipe_on_a_menu_cannot_be_deleted(small: Api) -> None:
    recipe_id = small("GET", "/recipes")[0]["id"]
    assert "My week" in small("DELETE", f"/recipes/{recipe_id}", expect=409)["detail"]


# --- Plans ------------------------------------------------------------------------------------


def test_plan_from_scratch_exports_and_imports(api: Api) -> None:
    plan = api("POST", "/meal-plans", {"name": "Empty"}, 201)
    assert plan["is_active"] and plan["key"] == "empty"
    package = api("GET", f"/meal-plans/{plan['id']}/export")
    assert api("POST", "/packages/validate", package)["valid"]
    second = api("POST", "/meal-plans", {"name": "Empty"}, 201)
    assert (second["key"], second["is_active"]) == ("empty_2", False)


def test_saving_a_plan_leaves_the_list_and_prep_ticks(imported: Api, meal_v2: Any) -> None:
    before = imported.plan()
    prep = before["prep_sessions"][0]
    step = prep["steps"][0]
    path = f"/meal-plans/{before['id']}"
    imported("PUT", f"{path}/prep-steps/{step['id']}", {"done": True})
    fields = ("description", "daily_targets", "days", "prep_sessions", "notes")
    body = {k: meal_v2[k] for k in fields} | {"name": "Renamed"}
    saved = imported("PUT", path, body)
    assert saved["name"] == "Renamed" and saved["shopping"] == before["shopping"]
    assert [(m["day"], m["slot"]) for m in saved["menu"]] == [
        (m["day"], m["slot"]) for m in before["menu"]
    ]
    assert [s["done"] for s in saved["prep_sessions"][0]["steps"]][:2] == [True, False]
    imported("DELETE", f"{path}/prep-ticks/{saved['prep_sessions'][0]['id']}", expect=204)
    assert not any(s["done"] for s in imported.plan()["prep_sessions"][0]["steps"])


def test_plan_errors_are_explained(small: Api) -> None:
    meals = [{"slot": "lunch", "recipe": "gone"}]
    body = plan_def(days=[{"day": "mon", "meals": meals}])
    assert "gone" in small("POST", "/meal-plans", body, 409)["detail"]
    twice = plan_def(days=[{"day": "mon", "meals": []}, {"day": "mon", "meals": []}])
    small("POST", "/meal-plans", twice, 409)


def test_switch_and_delete_plans(small: Api) -> None:
    first = small.plan()["id"]
    second = small("POST", "/meal-plans", {"name": "Other"}, 201)["id"]
    small("DELETE", f"/meal-plans/{first}", expect=409)
    small("POST", f"/meal-plans/{second}/activate")
    assert small.plan()["id"] == second
    small("DELETE", f"/meal-plans/{first}", expect=204)
    assert len(small("GET", "/recipes")) == 1


def test_another_users_data_is_out_of_reach(imported: Api, db: Any, client: TestClient) -> None:
    from app.auth.security import hash_password

    db.add(
        User(
            email="other@example.com", password_hash=hash_password("other pass 123"), timezone="UTC"
        )
    )
    db.flush()
    token = client.post(
        "/auth/login", json={"email": "other@example.com", "password": "other pass 123"}
    )
    other = Api(client, {"Authorization": f"Bearer {token.json()['token']}"})
    plan = imported.plan()
    path = f"/meal-plans/{plan['id']}"
    recipe_id, shop_id = plan["recipes"][0]["id"], plan["shopping"][0]["id"]
    assert other.plan() is None and other("GET", "/recipes") == []
    other("GET", path, expect=404)
    other("DELETE", path, expect=404)
    other("DELETE", f"/recipes/{recipe_id}", expect=404)
    other("PUT", f"{path}/shopping/{shop_id}", {"name": "x"}, 404)
    mine = other("POST", "/meal-plans", {"name": "Mine"}, 201)["id"]
    other("PUT", f"/meal-plans/{mine}/shopping/{shop_id}", {"name": "x"}, 404)
