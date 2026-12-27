"""AI suggestions, swaps, connector tokens, the MCP server and copy-and-paste."""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.ai_schemas import AiTargets
from app.api.workout_schemas import StagePut, TargetPut
from app.models import Note, ShoppingItem, Target, User
from app.models.enums import TargetSource, TargetStatus
from app.services import ai
from app.services import targets as targets_svc
from tests.test_targets import ROW, Gym, week


@pytest.fixture
def gym(client: TestClient, auth: dict[str, str], db: Session, user: User, training_v2: Any) -> Gym:
    assert client.post("/packages/import", json=training_v2, headers=auth).status_code == 200
    return Gym(db, user)


def suggest(gym: Gym, at: Any, workout: str = "gym_a", **target: Any) -> Any:
    body = AiTargets.model_validate(
        {"workout": workout, "targets": [{"sets": 3, "reason": "Because.", **target}]}
    )
    checked = ai.check_targets(gym.db, gym.user, body, gym.template().program, at)
    if checked.check.valid:
        ai.store_suggestions(gym.db, gym.user, checked)
    return checked.check


def slot(gym: Gym, at: Any, key: str = ROW) -> Any:
    return next(i for i in gym.plan(at).items if i.key == key)


# --- Suggestions ------------------------------------------------------------------------------


def test_a_suggestion_waits_next_to_the_current_target(gym: Gym) -> None:
    gym.do(week(1), ROW, [12, 12, 12])
    assert suggest(gym, week(1, 1), item=ROW, weight=60, reps=10).valid
    item = slot(gym, week(1, 1))
    assert (item.target.weight, item.target.source) == (62.5, TargetSource.rules)
    assert (item.suggestion.weight, item.suggestion.reps) == (60, 10)
    assert (item.suggestion.source, item.suggestion.status) == (
        TargetSource.ai,
        TargetStatus.proposed,
    )
    # Proposing again replaces it.
    suggest(gym, week(1, 1), item=ROW, weight=65, reps=8)
    assert slot(gym, week(1, 1)).suggestion.weight == 65


def test_accepting_and_dismissing(gym: Gym) -> None:
    gym.do(week(1), ROW, [12, 12, 12])
    suggest(gym, week(1, 1), item=ROW, weight=60, reps=10)
    targets_svc.dismiss_targets(gym.db, gym.user, [slot(gym, week(1, 1)).suggestion.id])
    item = slot(gym, week(1, 1))
    assert item.suggestion is None and item.target.weight == 62.5

    suggest(gym, week(1, 1), item=ROW, weight=60, reps=10)
    targets_svc.accept_targets(gym.db, gym.user, [slot(gym, week(1, 1)).suggestion.id])
    item = slot(gym, week(1, 1))
    assert item.suggestion is None
    assert (item.target.weight, item.target.status) == (60, TargetStatus.accepted)
    # Dismissing it afterwards brings the rules back.
    targets_svc.dismiss_targets(gym.db, gym.user, [item.target.id])
    assert slot(gym, week(1, 1)).target.weight == 62.5


def test_a_suggestion_keeps_the_users_own_target_until_accepted(gym: Gym) -> None:
    gym.do(week(1), ROW, [12, 12, 12])
    own = TargetPut(weight=70, sets=3, reps=8)
    targets_svc.put_target(gym.db, gym.user, gym.item(ROW).id, own, week(1, 1))
    suggest(gym, week(1, 1), item=ROW, weight=60, reps=10)
    assert slot(gym, week(1, 1)).target.weight == 70
    # Editing by hand is an answer too.
    targets_svc.put_target(gym.db, gym.user, gym.item(ROW).id, own, week(1, 1))
    assert slot(gym, week(1, 1)).suggestion is None


def test_a_suggestion_ends_when_the_exercise_is_done(gym: Gym) -> None:
    gym.do(week(1), ROW, [12, 12, 12])
    suggest(gym, week(1, 1), item=ROW, weight=60, reps=10)
    gym.do(week(2), ROW, [8, 8, 8], weight=62.5)
    item = slot(gym, week(2, 1))
    assert item.suggestion is None and item.target.source == TargetSource.rules


def test_a_swap_lasts_one_time(gym: Gym) -> None:
    gym.do(week(1), ROW, [12, 12, 12])
    assert suggest(gym, week(1, 1), item=ROW, exercise="seated_cable_row", weight=40, reps=10).valid
    item = slot(gym, week(1, 1))
    assert item.swap is None and item.suggestion.is_swap
    targets_svc.accept_targets(gym.db, gym.user, [item.suggestion.id])
    item = slot(gym, week(2))
    assert item.swap.exercise.key == "seated_cable_row" and item.target.weight == 40
    assert item.exercise.key == ROW

    # The user's own numbers keep the swapped exercise.
    own = TargetPut(weight=45, sets=3, reps=9)
    targets_svc.put_target(gym.db, gym.user, gym.item(ROW).id, own, week(2))
    item = slot(gym, week(2))
    assert item.swap.exercise.key == "seated_cable_row" and item.target.weight == 45

    gym.do(week(2), ROW, [10, 10, 10], weight=45, exercise="seated_cable_row")
    item = slot(gym, week(2, 1))
    assert item.swap is None and (item.target.weight, item.target.reps) == (62.5, 8)


def test_a_swap_also_ends_when_the_planned_exercise_is_done(gym: Gym) -> None:
    suggest(gym, week(1), item=ROW, exercise="seated_cable_row", weight=40, reps=10)
    targets_svc.accept_targets(gym.db, gym.user, [slot(gym, week(1)).suggestion.id])
    gym.do(week(1), ROW, [12, 12, 12])
    assert slot(gym, week(1, 1)).swap is None


def test_a_ladder_move_drops_suggestions_for_the_old_stage(gym: Gym) -> None:
    gym.do(week(4), "main_press", [12, 12, 12], weight=None)
    suggest(gym, week(4, 1), item="main_press", exercise="flat_db_press", weight=10, reps=8)
    targets_svc.put_stage(gym.db, gym.user, gym.ladder().id, StagePut(stage=2), week(4, 1))
    item = slot(gym, week(4, 1), "main_press")
    assert item.suggestion is None and item.exercise.key == "incline_db_press_neutral"


@pytest.mark.parametrize(
    ("target", "path", "text"),
    [
        ({"item": "chest_row", "reps": 8}, "targets[0].item", "No item"),
        ({"item": ROW, "reps": 15}, "targets[0].reps", "rep range"),
        ({"item": ROW, "seconds": 30}, "targets[0]", "uses reps"),
        ({"item": ROW, "exercise": "rowing", "reps": 8}, "targets[0].exercise", "library"),
        ({"item": ROW, "exercise": "side_plank", "reps": 8}, "targets[0].exercise", "measured"),
        ({"item": "main_press", "weight": 5, "reps": 8}, "targets[0].weight", "no load"),
    ],
)
def test_wrong_targets_are_explained(gym: Gym, target: Any, path: str, text: str) -> None:
    check = suggest(gym, week(1), **target)
    [error] = check.errors
    assert not check.valid and error.path == path and text in error.message and error.fix
    assert gym.db.scalars(select(Target)).all() == []


def test_today_counts_an_item_once(gym: Gym, client: TestClient, auth: dict[str, str]) -> None:
    gym.do(week(1), ROW, [12, 12, 12])
    suggest(gym, week(1, 1), item=ROW, weight=60, reps=10)
    [review] = client.get("/today", headers=auth).json()["reviews"]
    assert review["proposed"] == 1


# --- Copy and paste ---------------------------------------------------------------------------


def test_paste_shows_the_changes_then_applies_them(
    gym: Gym, client: TestClient, auth: dict[str, str]
) -> None:
    session = gym.do(week(1), ROW, [12, 12, 12])
    data = client.get(f"/sessions/{session}/analysis", headers=auth).json()["data"]
    assert data["workout"]["workout"] == "gym_a" and data["rules"]["target_rir"] == 2
    assert data["workout"]["exercises"][0]["sets"][0] == {"weight": 60, "reps": 12, "rir": 2}
    [row] = [i for i in data["next_time"]["items"] if i["item"] == ROW]
    assert row["target"]["weight"] == 62.5
    assert "push_up" in {e["id"] for e in data["exercise_library"]}

    reply = {
        "workout": "gym_a",
        "targets": [{"item": ROW, "weight": 60, "sets": 2, "reps": 10, "reason": "Poor sleep."}],
        "note": "Take it easy.",
    }
    url = f"/sessions/{session}/ai-targets"
    check = client.post(f"{url}/check", json=reply, headers=auth).json()
    assert check["valid"] and check["units"] == "kg"
    [change] = check["changes"]
    assert (change["current"]["weight"], change["new"]["weight"]) == (62.5, 60)
    assert slot(gym, week(1, 1)).suggestion is None  # checking saves nothing

    assert client.post(url, json=reply, headers=auth).status_code == 204
    target = slot(gym, week(1, 1)).target
    assert (target.weight, target.sets, target.status) == (60, 2, TargetStatus.accepted)
    [note] = client.get(f"/sessions/{session}", headers=auth).json()["notes"]
    assert (note["source"], note["body"]) == ("ai", "Take it easy.")

    broken = client.post(f"{url}/check", json={"workout": "gym_a"}, headers=auth).json()
    assert not broken["valid"] and broken["errors"][0]["path"] == "targets"
    assert client.post(url, json={"workout": "gym_a"}, headers=auth).status_code == 409


# --- Tokens -----------------------------------------------------------------------------------


def make_token(client: TestClient, auth: dict[str, str], kind: str) -> dict[str, Any]:
    response = client.post("/tokens", json={"name": "Claude", "kind": kind}, headers=auth)
    assert response.status_code == 201
    return response.json()


def test_a_connector_token_opens_only_the_mcp_server(
    client: TestClient, auth: dict[str, str]
) -> None:
    connector = make_token(client, auth, "connector")
    assert connector["token"].startswith("pbc_") and connector["kind"] == "connector"
    header = {"Authorization": f"Bearer {connector['token']}"}
    assert client.get("/today", headers=header).status_code == 401
    assert client.post("/tokens", json={"name": "x"}, headers=header).status_code == 401
    assert [t["kind"] for t in client.get("/tokens", headers=auth).json()] == ["connector"]


# --- MCP --------------------------------------------------------------------------------------


class Mcp:
    def __init__(self, client: TestClient, token: str) -> None:
        self.client = client
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json, text/event-stream",
        }

    def send(self, method: str, params: dict[str, Any]) -> Any:
        body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        return self.client.post("/mcp", json=body, headers=self.headers)

    def call(self, tool: str, **arguments: Any) -> Any:
        result = self.send("tools/call", {"name": tool, "arguments": arguments}).json()["result"]
        text = result["content"][0]["text"]
        if result.get("isError"):
            raise RuntimeError(text)
        return text if tool == "get_authoring_guide" else json.loads(text)


@pytest.fixture
def mcp(client: TestClient, auth: dict[str, str], db: Session) -> Mcp:
    @contextmanager
    def open_db() -> Iterator[Session]:
        yield db

    client.app.state.open_db = open_db  # type: ignore[attr-defined]
    return Mcp(client, make_token(client, auth, "connector")["token"])


def test_mcp_needs_a_live_connector_token(mcp: Mcp, client: TestClient, auth: Any) -> None:
    assert mcp.send("tools/list", {}).status_code == 200
    good = mcp.headers["Authorization"]
    personal = make_token(client, auth, "personal")["token"]
    for bad in ("", "Bearer nonsense", auth["Authorization"], f"Bearer {personal}"):
        mcp.headers["Authorization"] = bad
        response = mcp.send("tools/list", {})
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"
    [token] = [t for t in client.get("/tokens", headers=auth).json() if t["kind"] == "connector"]
    client.delete(f"/tokens/{token['id']}", headers=auth)
    mcp.headers["Authorization"] = good
    assert mcp.send("tools/list", {}).status_code == 401


def test_mcp_tools_are_described_and_marked(mcp: Mcp) -> None:
    tools = {t["name"]: t for t in mcp.send("tools/list", {}).json()["result"]["tools"]}
    read = {n for n, t in tools.items() if t["annotations"].get("readOnlyHint")}
    assert set(tools) - read == {
        "set_next_targets",
        "add_note",
        "import_plan_package",
        "update_shopping_list",
    }
    assert read == {
        "get_authoring_guide",
        "get_program",
        "get_latest_workout",
        "get_workout",
        "list_sessions",
        "get_exercise_history",
        "get_proposed_targets",
        "get_pain_log",
        "get_meal_plan",
        "get_shopping_list",
        "validate_plan_package",
    }
    assert all(t["description"] for t in tools.values())


def test_mcp_analyses_a_workout(mcp: Mcp, gym: Gym) -> None:
    with pytest.raises(RuntimeError, match="No workout has been completed"):
        mcp.call("get_latest_workout")
    gym.do(week(1), ROW, [10, 10, 10])
    session = gym.do(week(2), ROW, [12, 12, 12])
    gym.report(session, 2)
    latest = mcp.call("get_latest_workout")
    assert latest["session_id"] == str(session) and latest["report"]["pain"] == 2
    assert [s["reps"] for s in latest["exercises"][0]["before"][0]["sets"]] == [10, 10, 10]
    assert mcp.call("get_workout", session_id=str(session)) == latest
    assert len(mcp.call("list_sessions")["sessions"]) == 2
    assert len(mcp.call("get_exercise_history", exercise=ROW)["sessions"]) == 2
    with pytest.raises(RuntimeError, match="Did you mean 'chest_supported_row'"):
        mcp.call("get_exercise_history", exercise="chest_support_row")

    target = {"item": ROW, "weight": 60, "sets": 3, "reps": 12, "reason": "Once more."}
    assert mcp.call("set_next_targets", workout="gym_a", targets=[target])["saved"] == [ROW]
    [shown] = mcp.call("get_proposed_targets", workout="gym_a")["workouts"]
    [row] = [i for i in shown["items"] if i["item"] == ROW]
    assert row["target"]["source"] == "rules" and row["your_suggestion"]["weight"] == 60
    with pytest.raises(RuntimeError, match=r"(?s)Nothing was saved.*rep range"):
        mcp.call("set_next_targets", workout="gym_a", targets=[target | {"reps": 20}])

    mcp.call("add_note", text="Good work.")
    assert gym.db.scalars(select(Note.body)).all() == ["Good work."]


def test_mcp_changes_plans(mcp: Mcp, gym: Gym, meal_v2: Any) -> None:
    assert mcp.call("get_authoring_guide").startswith("# Authoring guide")
    program = mcp.call("get_program")
    assert program["state"]["ladder_stages"] == {"main_press": 1}
    package = program["package"]
    package["workouts"][0]["name"] = "Upper"
    assert mcp.call("validate_plan_package", package=package)["valid"]
    assert gym.template().name != "Upper"
    assert mcp.call("import_plan_package", package=package)["imported"]
    gym.db.expire_all()
    assert gym.template().name == "Upper"
    package["workouts"][0]["items"][0]["sets"] = 0
    failed = mcp.call("import_plan_package", package=package)
    assert not failed["imported"] and failed["errors"][0]["path"] == "workouts[0].items[0].sets"

    with pytest.raises(RuntimeError, match="no active meal plan"):
        mcp.call("get_shopping_list")
    assert mcp.call("import_plan_package", package=meal_v2)["imported"]
    assert mcp.call("get_meal_plan")["package"]["id"] == meal_v2["id"]


def test_mcp_changes_the_shopping_list(mcp: Mcp, client: TestClient, auth: Any, meal_v2: Any,
                                       db: Session) -> None:  # fmt: skip
    client.post("/packages/import", json=meal_v2, headers=auth)
    first = mcp.call("get_shopping_list")["items"][0]
    changes = [
        {"name": first["name"].upper(), "checked": True},
        {"name": "Coffee", "amount": 1, "unit": "bag"},
    ]
    done = mcp.call("update_shopping_list", changes=changes)
    assert done == {"changed": [first["name"].upper()], "added": ["Coffee"]}
    items = {i["name"].lower(): i for i in mcp.call("get_shopping_list")["items"]}
    assert items[first["name"].lower()].get("amount") == first.get("amount")
    assert items[first["name"].lower()]["checked"] and items["coffee"]["unit"] == "bag"

    with pytest.raises(RuntimeError, match="No such shopping item"):
        mcp.call("update_shopping_list", changes=[{"name": "Tea"}, {"name": "X", "remove": True}])
    assert mcp.call("update_shopping_list", changes=[{"name": "Coffee", "remove": True}])
    assert db.scalar(select(ShoppingItem).where(ShoppingItem.name.in_(["Coffee", "Tea"]))) is None
