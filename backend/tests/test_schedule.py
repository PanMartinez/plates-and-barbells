"""The calendar: program weeks, effective sets, and which workout is due today."""

from datetime import date, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.domain.schedule import (
    TemplateSlot,
    choose_today,
    effective_sets,
    is_deload,
    program_week,
    week_start,
)
from app.models.enums import Weekday
from app.packages.training import TrainingRules

START = date(2027, 1, 4)  # a Monday
RULES = TrainingRules.model_validate(
    {
        "deload_weeks": [6, 12, 18],
        "deload_set_reduction": 1,
        "set_overrides": [{"from_week": 13, "muscle_groups": ["legs"], "sets": 2}],
    }
)


@pytest.mark.parametrize(
    ("day", "week"),
    [
        (date(2026, 12, 26), 1),  # before the start: week 1
        (START, 1),
        (START + timedelta(days=6), 1),  # Sunday of week 1
        (START + timedelta(days=7), 2),
        (START + timedelta(weeks=18), 19),
        (START + timedelta(weeks=30), 19),  # after the end it stays on the last week
    ],
)
def test_program_week(day: date, week: int) -> None:
    assert program_week(START, day, 19) == week


@given(st.dates(min_value=date(2020, 1, 1), max_value=date(2035, 1, 1)))
def test_week_start_is_in_the_same_program_week(day: date) -> None:
    first = week_start(START, day)
    assert 0 <= (day - first).days < 7
    assert first.weekday() == START.weekday()


@pytest.mark.parametrize(
    ("week", "group", "planned", "expected"),
    [
        (1, "legs", 3, 3),
        (6, "legs", 3, 2),  # deload: one set fewer
        (6, "chest", 1, 1),  # never below one set
        (13, "legs", 3, 2),  # override from week 13
        (13, "chest", 3, 3),
        (18, "legs", 3, 1),  # override, then the deload reduction
        (19, "legs", 3, 2),
    ],
)
def test_effective_sets(week: int, group: str, planned: int, expected: int) -> None:
    assert effective_sets(RULES, week, planned, group, "any") == expected


def test_override_by_exercise_and_until_week() -> None:
    rules = TrainingRules.model_validate(
        {
            "set_overrides": [
                {"from_week": 2, "until_week": 3, "exercises": ["face_pull"], "sets": 4},
                {"from_week": 3, "exercises": ["face_pull"], "sets": 1},
            ]
        }
    )
    assert [effective_sets(rules, w, 2, "shoulders", "face_pull") for w in (1, 2, 3, 4)] == [
        2,
        4,
        1,
        1,
    ]  # the last matching override wins


def test_is_deload() -> None:
    assert is_deload(RULES, 6) and not is_deload(RULES, 7)


# --- Today's workout --------------------------------------------------------------------------

A = TemplateSlot("a", Weekday.mon, optional=False, position=0)
B = TemplateSlot("b", Weekday.thu, optional=False, position=1)
C = TemplateSlot("c", Weekday.sun, optional=True, position=2)
PLAN = [A, B, C]


def choose(
    day: date, done_week: set[str] = frozenset(), done_today: set[str] = frozenset()
) -> object:
    return choose_today(PLAN, day, week_start(START, day), set(done_week), set(done_today))


def test_monday_suggests_gym_a() -> None:
    choice = choose(START)
    assert choice.suggested == A and choice.catch_up == [] and choice.next_up == B


def test_rest_day_shows_next_workout() -> None:
    choice = choose(START + timedelta(days=1), {"a"})
    assert choice.suggested is None and choice.next_up == B


def test_missed_monday_is_offered_as_catch_up() -> None:
    tuesday = START + timedelta(days=1)
    choice = choose(tuesday)
    assert choice.scheduled is None
    assert choice.catch_up == [A] and choice.suggested == A


def test_scheduled_wins_over_catch_up() -> None:
    thursday = START + timedelta(days=3)
    choice = choose(thursday)
    assert choice.suggested == B and choice.catch_up == [A]


def test_optional_workouts_are_not_caught_up() -> None:
    next_monday = START + timedelta(days=7)
    choice = choose(next_monday)  # last week's C was missed, but a new week has begun
    assert choice.catch_up == [] and choice.suggested == A


def test_done_today_and_done_this_week() -> None:
    choice = choose(START, {"a"}, {"a"})
    assert choice.scheduled is None and choice.done_today == [A]
    assert choice.next_up == B


def test_catch_up_done_today_clears_it() -> None:
    tuesday = START + timedelta(days=1)
    choice = choose(tuesday, {"a"}, {"a"})
    assert choice.catch_up == [] and choice.suggested is None


def test_end_of_week_wraps_next_up_to_the_first_workout() -> None:
    sunday = START + timedelta(days=6)
    choice = choose(sunday, {"a", "b", "c"})
    assert choice.next_up == A


def test_before_the_start_uses_the_same_weekdays() -> None:
    saturday_before = date(2027, 1, 2)
    sunday_before = date(2027, 1, 3)
    assert choose(saturday_before).suggested == A  # Monday's workout is caught up
    assert choose(sunday_before, {"a", "b"}).suggested == C


def test_templates_without_weekday_are_never_suggested() -> None:
    free = TemplateSlot("free", None, optional=False, position=3)
    choice = choose_today([free], START, START, set(), set())
    assert choice.suggested is None and choice.next_up is None
