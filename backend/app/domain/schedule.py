"""Calendar logic: the program week, deloads, effective sets, and which workout is due today.

Everything here is pure: plain values in, plain values out, no database.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from app.models.enums import Weekday
from app.packages.training import TrainingRules


def program_week(start: date, today: date, weeks: int) -> int:
    """Week number on a given day, counted by the calendar from the start date.

    Before the start date it is week 1, so practice sessions set baselines without using up a
    week. After the last week it stays at the last week.
    """
    if today < start:
        return 1
    return min((today - start).days // 7 + 1, weeks)


def week_start(start: date, today: date) -> date:
    """First day of the program week containing today (also before the start date)."""
    return today - timedelta(days=(today - start).days % 7)


def calendar_week(start: date, day: date) -> int:
    """Weeks since the start date, not limited to the program (week 1 is 1, before it 0, -1...)."""
    return (day - start).days // 7 + 1


def next_occurrence(start: date, today: date, done_this_week: bool) -> date:
    """A day in the week a workout is next due: this week, or the next one once it is done."""
    return week_start(start, today) + timedelta(days=7) if done_this_week else today


def is_deload(rules: TrainingRules, week: int) -> bool:
    return week in rules.deload_weeks


def effective_sets(
    rules: TrainingRules, week: int, planned_sets: int, muscle_group: str, exercise_key: str
) -> int:
    """Planned sets after set overrides and the deload reduction (never fewer than 1).

    When several overrides match, the last one listed wins.
    """
    sets = planned_sets
    for override in rules.set_overrides:
        if override.from_week > week:
            continue
        if override.until_week is not None and week > override.until_week:
            continue
        if muscle_group in override.muscle_groups or exercise_key in override.exercises:
            sets = override.sets
    if is_deload(rules, week):
        sets = max(1, sets - rules.deload_set_reduction)
    return sets


@dataclass(frozen=True)
class TemplateSlot:
    id: Any
    weekday: Weekday | None
    optional: bool
    position: int


@dataclass(frozen=True)
class TodayChoice:
    scheduled: TemplateSlot | None
    """The workout whose weekday is today, unless it is already done."""
    catch_up: list[TemplateSlot]
    """Required workouts from earlier this week that were not done, oldest first."""
    next_up: TemplateSlot | None
    """The next workout after today, for a rest day."""
    done_today: list[TemplateSlot]

    @property
    def suggested(self) -> TemplateSlot | None:
        if self.scheduled is not None:
            return self.scheduled
        return self.catch_up[0] if self.catch_up else None


def choose_today(
    templates: Sequence[TemplateSlot],
    today: date,
    start_of_week: date,
    done_this_week: set[Any],
    done_today: set[Any],
) -> TodayChoice:
    """Weekday-anchored choice with catch-up. Missed required workouts are offered, not forced."""

    def offset(slot: TemplateSlot) -> int:
        assert slot.weekday is not None
        return (slot.weekday.index - start_of_week.weekday()) % 7

    today_offset = (today - start_of_week).days
    dated = sorted(
        (t for t in templates if t.weekday is not None), key=lambda t: (offset(t), t.position)
    )
    scheduled = next(
        (t for t in dated if offset(t) == today_offset and t.id not in done_this_week), None
    )
    catch_up = [
        t
        for t in dated
        if offset(t) < today_offset and not t.optional and t.id not in done_this_week
    ]
    later = [t for t in dated if offset(t) > today_offset and t.id not in done_this_week]
    next_up = later[0] if later else (dated[0] if dated else None)
    return TodayChoice(
        scheduled=scheduled,
        catch_up=catch_up,
        next_up=next_up,
        done_today=[t for t in templates if t.id in done_today],
    )
