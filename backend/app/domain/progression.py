"""The progression engine: what to do next time, from what was logged.

Pure and deterministic: plain values in, plain values out, no database and no clock. The target
is always worked out again from the whole history, so editing a past session, a late pain answer
or a changed plan needs no special handling.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_CEILING, Decimal
from statistics import median_low
from typing import Any

from app.models.enums import Tracking
from app.packages.training import TrainingRules

CENT = Decimal("0.01")


@dataclass(frozen=True)
class LoggedSet:
    weight: Decimal | None = None
    reps: int | None = None
    seconds: int | None = None
    rir: int | None = None
    """0-3 as logged, 4 means "4 or more", None means the question was skipped."""


@dataclass(frozen=True)
class Performance:
    """The working sets of one completed session, for one item and its planned exercise."""

    session_id: Any
    week: int
    sets: tuple[LoggedSet, ...]
    required_sets: int
    """How many sets the plan asked for that week."""
    is_deload: bool = False
    held: bool = False
    """Done while a pain hold applied, so it does not count towards a regression."""


@dataclass(frozen=True)
class ExerciseSpec:
    name: str
    tracking: Tracking
    increment: Decimal
    loadable: bool = False


@dataclass(frozen=True)
class ItemSpec:
    sets: int
    """Sets for the next occurrence, after set overrides and the deload reduction."""
    target_rir: int
    rep_min: int | None = None
    rep_max: int | None = None
    seconds: int | None = None


@dataclass(frozen=True)
class NextStage:
    name: str
    earliest_week: int


@dataclass(frozen=True)
class Occurrence:
    """The next time the workout is done."""

    week: int
    is_deload: bool = False
    hold_reason: str | None = None
    """Set while a pain hold applies to this item."""


@dataclass(frozen=True)
class Proposal:
    weight: Decimal | None
    sets: int
    reps: int | None
    seconds: int | None
    reason: str


def fmt(value: Decimal) -> str:
    return f"{value.normalize():f}"


def _step(exercise: ExerciseSpec) -> Decimal:
    return exercise.increment if exercise.increment > 0 else Decimal(1)


def _usable(performance: Performance, tracking: Tracking) -> Performance | None:
    """Drop sets that do not fit the exercise's tracking type."""
    timed = tracking == Tracking.time
    sets = tuple(s for s in performance.sets if (s.seconds if timed else s.reps) is not None)
    if not sets:
        return None
    return Performance(
        performance.session_id,
        performance.week,
        sets,
        performance.required_sets,
        performance.is_deload,
        performance.held,
    )


def working_weight(sets: Sequence[LoggedSet]) -> Decimal | None:
    """The typical load of a session: the middle weight, the lighter one when it is a tie."""
    weights = [s.weight for s in sets if s.weight is not None]
    return median_low(weights) if weights else None


def reduced_weight(weight: Decimal, step: Decimal, percent: float) -> Decimal | None:
    """Cut by at least `percent` and at least one step, staying on the weights in use.

    None when the weight is already at the lightest step.
    """
    cut = weight * Decimal(str(percent)) / 100
    steps = max(Decimal(1), (cut / step).to_integral_value(ROUND_CEILING))
    while steps > 0:
        if weight - steps * step > 0:
            return (weight - steps * step).quantize(CENT)
        steps -= 1
    return None


def start_weight(previous: Decimal | None, increment: Decimal) -> Decimal | None:
    """First weight after a ladder move: half the previous stage's, rounded down to a step."""
    if previous is None or previous <= 0:
        return None
    step = increment if increment > 0 else Decimal(1)
    return max(step, previous / 2 // step * step).quantize(CENT)


def _missed(performance: Performance, low: int) -> bool:
    """More than half of the sets fell short of the bottom of the range."""
    short = sum(1 for s in performance.sets if (s.reps or 0) < low)
    return short * 2 > len(performance.sets)


def _miss_streak(history: Sequence[Performance], low: int) -> int:
    """Sessions in a row that missed the range, newest first, since the load was last cut."""
    streak = 0
    current: Decimal | None = None
    for performance in history:
        if performance.is_deload or performance.held:
            continue
        weight = working_weight(performance.sets) or Decimal(0)
        if current is not None and weight > current:
            break
        if not _missed(performance, low):
            break
        current = weight
        streak += 1
    return streak


def next_target(
    item: ItemSpec,
    exercise: ExerciseSpec,
    history: Sequence[Performance],
    rules: TrainingRules,
    when: Occurrence,
    units: str = "kg",
    next_stage: NextStage | None = None,
    alternatives: Sequence[str] = (),
) -> Proposal | None:
    """The proposed target for one item. `history` is newest first, planned exercise only.

    None when the exercise has never been done: the first entry becomes the baseline.
    """
    done = [p for p in (_usable(p, exercise.tracking) for p in history) if p is not None]
    if not done:
        return None
    # Deload sessions are easy on purpose, so the last normal session decides.
    basis = next((p for p in done if not p.is_deload), done[0])
    timed = exercise.tracking == Tracking.time

    weight = None if timed else working_weight(basis.sets)
    if exercise.loadable and not timed:
        weight = weight or Decimal(0)
    if timed:
        lowest = min(s.seconds or 0 for s in basis.sets)
        floor, top = item.seconds or 1, None
    else:
        lowest = min(s.reps or 0 for s in basis.sets)
        floor, top = item.rep_min or 1, item.rep_max

    def amount(value: int) -> int:
        value = max(value, floor)
        return value if top is None else min(value, top)

    def propose(value: int, reason: str, load: Decimal | None = weight) -> Proposal:
        value = amount(value)
        return Proposal(
            weight=load,
            sets=item.sets,
            reps=None if timed else value,
            seconds=value if timed else None,
            reason=reason,
        )

    # --- Holds: nothing goes up or down -------------------------------------------------------
    if when.hold_reason is not None:
        extra = f" Week {when.week} is also a deload, with fewer sets." if when.is_deload else ""
        return propose(lowest, f"Held: {when.hold_reason}{extra}")
    if when.is_deload:
        return propose(lowest, f"Deload week {when.week}: same load, fewer sets, no increase.")
    if basis.is_deload:
        return propose(lowest, "Only done in a deload week so far: same load again.")

    # --- Regression ---------------------------------------------------------------------------
    since = f" (week {basis.week}, before the deload)" if done[0].is_deload else ""
    if not timed and not basis.held and _missed(basis, floor):
        streak = _miss_streak(done, floor)
        if weight and streak >= rules.regression_after_sessions:
            lighter = reduced_weight(weight, _step(exercise), rules.regression_pct)
            if lighter is not None:
                return propose(
                    floor,
                    f"-{fmt(weight - lighter)} {units}: most sets fell below {floor} reps "
                    f"{streak} sessions running{since}.",
                    lighter,
                )
        return propose(floor, f"Most sets fell below {floor} reps{since}: same again, aim for "
                              f"{floor} in every set.")  # fmt: skip

    # --- No failure, unfinished work, or too close to failure ------------------------------------
    logged_rir = [s.rir for s in basis.sets if s.rir is not None]
    if 0 in logged_rir:
        return propose(
            lowest,
            f"A set went to failure (RIR 0){since}: no increase. "
            f"Stop with {item.target_rir} in reserve.",
        )

    goal = floor if timed else (top or floor)
    unit_word = "s" if timed else "reps"
    if lowest < goal:
        if timed:
            return propose(goal, f"Not every hold reached {goal} s{since}: same again.")
        return propose(
            lowest + 1,
            f"Same load, one more rep: every set at {amount(lowest + 1)} or more{since}.",
        )
    if len(basis.sets) < basis.required_sets:
        return propose(
            lowest,
            f"Only {len(basis.sets)} of {basis.required_sets} sets logged{since}: "
            "do them all before going up.",
        )
    if logged_rir and min(logged_rir) < item.target_rir:
        return propose(
            lowest,
            f"{goal} {unit_word} reached, but at RIR {min(logged_rir)}{since}: "
            f"repeat until it leaves {item.target_rir} in reserve.",
        )

    # --- Progress -----------------------------------------------------------------------------
    note = "" if logged_rir else " RIR not logged."
    if timed:
        return propose(
            lowest + rules.seconds_increment,
            f"+{rules.seconds_increment} s: every hold was completed{since}.{note}",
        )
    if weight is not None and (exercise.tracking == Tracking.weight_reps or exercise.loadable):
        heavier = (weight + _step(exercise)).quantize(CENT)
        return propose(
            floor,
            f"+{fmt(_step(exercise))} {units}: every set reached {goal} reps{since}.{note}",
            heavier,
        )
    if exercise.tracking == Tracking.weight_reps:
        return propose(goal, "No weight was logged. Enter one to start progressing.")

    # Bodyweight at the top of the range: reps never go past it.
    if next_stage is not None:
        ready = when.week >= next_stage.earliest_week
        hint = f"move up to {next_stage.name}" + (
            "" if ready else f" from week {next_stage.earliest_week}"
        )
    elif alternatives:
        hint = "swap to " + " or ".join(alternatives)
    else:
        hint = "add resistance or pick a harder variation"
    return propose(goal, f"Top of the range reached{since}. To progress, {hint}.{note}")


# --- Pain holds -------------------------------------------------------------------------------


@dataclass(frozen=True)
class PainReport:
    at: datetime
    """When the session started."""
    calendar_week: int
    """Weeks since the program start, not limited to the program's length."""
    pain: int | None
    pain_next_day: int | None


@dataclass(frozen=True)
class Hold:
    since: datetime
    last_week: int
    """Last calendar week the load is held, inclusive."""
    reason: str


def find_holds(rules: TrainingRules, reports: Sequence[PainReport]) -> list[Hold]:
    """Every pain report above a threshold holds the load for the following hold_weeks."""
    rule = rules.pain_hold
    if rule is None:
        return []
    holds = []
    for report in reports:
        if report.pain is not None and report.pain > rule.during_session_above:
            what = f"pain {report.pain}/10 during a session"
        elif (
            rule.next_morning_above is not None
            and report.pain_next_day is not None
            and report.pain_next_day > rule.next_morning_above
        ):
            what = f"pain {report.pain_next_day}/10 the day after a session"
        else:
            continue
        weeks = "week" if rule.hold_weeks == 1 else "weeks"
        holds.append(
            Hold(
                since=report.at,
                last_week=report.calendar_week + rule.hold_weeks,
                reason=f"{what}, so the load stays for {rule.hold_weeks} {weeks}.",
            )
        )
    return holds


def active_hold(
    holds: Sequence[Hold], calendar_week: int, before: datetime | None = None
) -> Hold | None:
    """The hold that lasts longest in a given week. `before`: only pain reported earlier."""
    active = [
        h for h in holds if calendar_week <= h.last_week and (before is None or h.since < before)
    ]
    return max(active, key=lambda h: (h.last_week, h.since), default=None)


# --- Ladders ----------------------------------------------------------------------------------


def suggested_stage(
    current: int,
    earliest_weeks: dict[int, int],
    when: Occurrence,
    hold: Hold | None,
    stage_since: datetime | None,
) -> int | None:
    """The stage to offer: one back after pain, one up once its week has come. Never automatic.

    After stepping back, the same pain does not suggest stepping back again.
    """
    if hold is not None:
        fresh = stage_since is None or hold.since >= stage_since
        return current - 1 if fresh and current - 1 in earliest_weeks else None
    if when.is_deload:
        return None
    following = current + 1
    if following in earliest_weeks and when.week >= earliest_weeks[following]:
        return following
    return None
