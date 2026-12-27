"""Plan-package validation: the real files, migrations, and errors that name the field and fix."""

import copy
from typing import Any

import pytest

from app.packages.common import slugify
from app.packages.validation import validate_package
from tests.conftest import FIXTURES, load_json


def issues(raw: Any, **kwargs: Any) -> list[dict[str, Any]]:
    return [i.model_dump() for i in validate_package(raw, **kwargs).issues]


def paths(raw: Any) -> list[str]:
    return [i["path"] for i in issues(raw) if i["severity"] == "error"]


# --- The real plans ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["training_v2", "meal_v2", "training_v1", "meal_v1"])
def test_real_plans_are_valid_without_warnings(name: str, request: pytest.FixtureRequest) -> None:
    outcome = validate_package(request.getfixturevalue(name))
    assert outcome.valid, outcome.issues
    assert outcome.issues == []


def test_v1_training_migrates_to_the_v2_file(training_v1: Any) -> None:
    training_v2 = load_json(FIXTURES / "v2" / "training-plan.json")  # the same plan, as it was
    outcome = validate_package(training_v1)
    assert outcome.version_in == 1
    migrated = outcome.package.model_dump()
    expected = validate_package(training_v2).package.model_dump()
    # The v2 file only adds a hand-picked id; everything else is the mechanical migration.
    assert migrated["id"] == slugify(training_v1["name"])
    migrated["id"] = expected["id"]
    assert migrated == expected


def test_v1_meal_plan_migrates_and_v2_only_adds_ids_and_aliases(meal_v1: Any, meal_v2: Any) -> None:
    migrated = validate_package(meal_v1).package.model_dump()
    expected = validate_package(meal_v2).package.model_dump()
    for recipe in expected["recipes"]:
        for ingredient in recipe["ingredients"]:
            ingredient["shopping_item"] = None
    migrated["id"] = expected["id"]
    assert migrated == expected


def test_migration_does_not_modify_the_input(training_v1: Any) -> None:
    before = copy.deepcopy(training_v1)
    validate_package(training_v1)
    assert training_v1 == before


def test_v1_increment_kg_becomes_increment(training_v1: Any) -> None:
    pkg = validate_package(training_v1).package
    by_id = {e.id: e for e in pkg.exercises}
    assert by_id["barbell_bench_press"].increment == 2.5
    assert by_id["push_up"].increment == 0


# --- Envelope errors --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "path", "fix_part"),
    [
        ([], "(package)", "format"),
        ({"version": 2}, "format", "training-plan, meal-plan"),
        ({"format": "workout", "version": 1}, "format", "training-plan"),
        ({"format": "training-plan"}, "version", "1 to 2"),
        ({"format": "training-plan", "version": 3}, "version", "1 to 2"),
        ({"format": "training-plan", "version": "1"}, "version", "whole number"),
        ({"format": "training-plan", "version": True}, "version", "whole number"),
    ],
)
def test_envelope_errors(raw: Any, path: str, fix_part: str) -> None:
    [issue] = issues(raw)
    assert issue["path"] == path
    assert fix_part in issue["fix"]


def test_expected_format_mismatch(meal_v2: Any) -> None:
    [issue] = issues(meal_v2, expected_format="training-plan")
    assert issue["path"] == "format"
    assert "meal-plan" in issue["fix"]


# --- Structural errors name the exact field ---------------------------------------------------


def test_missing_field(training_v2: Any) -> None:
    del training_v2["workouts"][1]["items"][3]["sets"]
    [issue] = issues(training_v2)
    assert issue["path"] == "workouts[1].items[3].sets"
    assert issue["fix"] == "Add the required field 'sets'."


def test_misspelt_field_suggests_the_right_one(training_v2: Any) -> None:
    item = training_v2["workouts"][0]["items"][1]
    item["rep"] = item.pop("reps")
    found = {i["path"]: i for i in issues(training_v2)}
    assert "Did you mean 'reps'?" in found["workouts[0].items[1].rep"]["fix"]
    assert "Allowed fields here:" in found["workouts[0].items[1].rep"]["fix"]


def test_misspelt_rules_field(training_v2: Any) -> None:
    training_v2["rules"]["target_ri"] = 2
    [issue] = issues(training_v2)
    assert issue["path"] == "rules.target_ri"
    assert "Did you mean 'target_rir'?" in issue["fix"]


def test_bad_enum_lists_allowed_values(training_v2: Any) -> None:
    training_v2["exercises"][0]["tracking"] = "reps"
    [issue] = issues(training_v2)
    assert issue["path"] == "exercises[0].tracking"
    assert "'weight_reps', 'bodyweight_reps' or 'time'" in issue["fix"]


def test_bad_weekday(training_v2: Any) -> None:
    training_v2["workouts"][0]["weekday"] = "monday"
    [issue] = issues(training_v2)
    assert issue["path"] == "workouts[0].weekday"
    assert "'mon'" in issue["fix"]


def test_bad_key_suggests_snake_case(training_v2: Any) -> None:
    training_v2["exercises"][0]["id"] = "Push Up"
    found = {i["path"]: i for i in issues(training_v2)}
    assert "'push_up'" in found["exercises[0].id"]["fix"]


def test_bad_date(training_v2: Any) -> None:
    training_v2["start_date"] = "04/01/2027"
    [issue] = issues(training_v2)
    assert issue["path"] == "start_date"
    assert "YYYY-MM-DD" in issue["fix"]


def test_number_as_string(training_v2: Any) -> None:
    training_v2["exercises"][1]["increment"] = "2 kg"
    [issue] = issues(training_v2)
    assert issue["path"] == "exercises[1].increment"
    assert "plain JSON number" in issue["fix"]


@pytest.mark.parametrize(
    ("change", "message_part"),
    [
        ({"reps": [12, 8]}, "low <= high"),
        ({"reps": [0, 8]}, "low <= high"),
        ({"seconds": 30}, "exactly one of reps or seconds"),
        ({"ladder": "main_press"}, "exactly one of exercise or ladder"),
    ],
)
def test_item_shape_rules(training_v2: Any, change: dict[str, Any], message_part: str) -> None:
    training_v2["workouts"][0]["items"][1].update(change)
    [issue] = issues(training_v2)
    assert issue["path"] == "workouts[0].items[1]"
    assert message_part in issue["message"]


def test_set_override_needs_a_selector(training_v2: Any) -> None:
    training_v2["rules"]["set_overrides"][0]["muscle_groups"] = []
    [issue] = issues(training_v2)
    assert issue["path"] == "rules.set_overrides[0]"


def test_duplicate_deload_weeks(training_v2: Any) -> None:
    training_v2["rules"]["deload_weeks"] = [6, 6]
    assert paths(training_v2) == ["rules"]


# --- Reference and consistency errors ---------------------------------------------------------


def test_unknown_exercise_suggests_closest(training_v2: Any) -> None:
    training_v2["workouts"][1]["items"][0]["exercise"] = "goblet_squats"
    [issue] = issues(training_v2)
    assert issue["path"] == "workouts[1].items[0].exercise"
    assert "Did you mean 'goblet_squat'?" in issue["fix"]


def test_unknown_alternative(training_v2: Any) -> None:
    training_v2["workouts"][1]["items"][0]["alternatives"] = ["front_squat"]
    assert paths(training_v2) == ["workouts[1].items[0].alternatives[0]"]


def test_alternative_equal_to_exercise(training_v2: Any) -> None:
    training_v2["workouts"][1]["items"][0]["alternatives"] = ["goblet_squat"]
    assert paths(training_v2) == ["workouts[1].items[0].alternatives[0]"]


def test_unknown_ladder_and_pain_hold_ladder(training_v2: Any) -> None:
    training_v2["workouts"][0]["items"][0]["ladder"] = "press"
    training_v2["rules"]["pain_hold"] = {
        "applies_to_ladder": "press",
        "during_session_above": 3,
        "hold_weeks": 2,
    }
    assert sorted(paths(training_v2)) == [
        "rules.pain_hold.applies_to_ladder",
        "workouts[0].items[0].ladder",
    ]


def test_ladder_stage_unknown_exercise_and_gap(training_v2: Any) -> None:
    stages = training_v2["ladders"][0]["stages"]
    stages[1]["exercise"] = "incline_press"
    stages[3]["stage"] = 6
    assert sorted(paths(training_v2)) == ["ladders[0].stages", "ladders[0].stages[1].exercise"]


def test_duplicate_ids(training_v2: Any) -> None:
    training_v2["exercises"].append(dict(training_v2["exercises"][0]))
    training_v2["workouts"][1]["id"] = "gym_a"
    assert sorted(paths(training_v2)) == ["exercises[28].id", "workouts[1].id"]


def test_repeated_exercise_in_a_workout_gets_distinct_item_keys(training_v2: Any) -> None:
    items = training_v2["workouts"][2]["items"]
    items.append(dict(items[0]))
    pkg = validate_package(training_v2).package
    assert pkg.workouts[2].item_keys()[-1] == "incline_db_press_2"


def test_explicit_duplicate_item_ids(training_v2: Any) -> None:
    items = training_v2["workouts"][2]["items"]
    items[0]["id"] = "a"
    items[1]["id"] = "a"
    assert paths(training_v2) == ["workouts[2].items[1].id"]


def test_weeks_out_of_range(training_v2: Any) -> None:
    training_v2["rules"]["deload_weeks"] = [6, 20]
    training_v2["rules"]["set_overrides"][0]["from_week"] = 25
    training_v2["ladders"][0]["stages"][3]["earliest_week"] = 30
    assert sorted(paths(training_v2)) == [
        "ladders[0].stages[3].earliest_week",
        "rules.deload_weeks[1]",
        "rules.set_overrides[0].from_week",
    ]


def test_tracking_must_fit_reps_or_seconds(training_v2: Any) -> None:
    plank = training_v2["workouts"][2]["items"][5]
    plank["reps"] = [30, 30]
    del plank["seconds"]
    training_v2["workouts"][2]["items"][0]["reps"] = None
    training_v2["workouts"][2]["items"][0]["seconds"] = 30
    found = {i["path"]: i for i in issues(training_v2)}
    assert "uses reps" in found["workouts[2].items[5].exercise"]["message"]
    assert "uses seconds" in found["workouts[2].items[0].exercise"]["message"]


def test_ladder_with_timed_item_checks_every_stage(training_v2: Any) -> None:
    press = training_v2["workouts"][0]["items"][0]
    del press["reps"]
    press["seconds"] = 30
    errors = [i for i in issues(training_v2) if i["path"] == "workouts[0].items[0].ladder"]
    assert len(errors) == 4


def test_warnings_do_not_block(training_v2: Any) -> None:
    training_v2["exercises"][1]["increment"] = 0
    training_v2["workouts"][0]["items"][1]["per_side"] = True
    training_v2["rules"]["set_overrides"][0]["muscle_groups"].append("glutes")
    outcome = validate_package(training_v2)
    assert outcome.valid
    assert sorted(i.path for i in outcome.warnings) == [
        "exercises[1].increment",
        "rules.set_overrides[0].muscle_groups[1]",
        "workouts[0].items[1].per_side",
    ]


def test_loadable_rules(training_v2: Any) -> None:
    training_v2["exercises"][0]["loadable"] = True  # push_up, increment 0
    training_v2["exercises"][1]["loadable"] = True  # weight_reps
    assert sorted(paths(training_v2)) == ["exercises[0].increment", "exercises[1].loadable"]


# --- Meal plan --------------------------------------------------------------------------------


def test_meal_unknown_recipe_and_alias(meal_v2: Any) -> None:
    meal_v2["days"][0]["meals"][0]["recipe"] = "skyr_oat"
    meal_v2["recipes"][0]["ingredients"][0]["shopping_item"] = "Rolled oats"
    found = {i["path"]: i for i in issues(meal_v2)}
    assert "Did you mean 'skyr_oats'?" in found["days[0].meals[0].recipe"]["fix"]
    # Only a warning: the user may have taken the item off the list since.
    assert found["recipes[0].ingredients[0].shopping_item"]["severity"] == "warning"


def test_meal_duplicate_days_and_recipes(meal_v2: Any) -> None:
    meal_v2["days"][1]["day"] = "mon"
    meal_v2["recipes"].append(dict(meal_v2["recipes"][0]))
    assert sorted(paths(meal_v2)) == ["days[1].day", "recipes[7].id"]


def test_meal_negative_amount(meal_v2: Any) -> None:
    meal_v2["recipes"][0]["ingredients"][0]["amount"] = 0
    [issue] = issues(meal_v2)
    assert issue["path"] == "recipes[0].ingredients[0].amount"
    assert issue["fix"].startswith("Change the value")
