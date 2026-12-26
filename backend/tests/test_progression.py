"""The progression engine, rule by rule. Pure: no database."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal as D

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.domain.progression import (
    ExerciseSpec,
    Hold,
    ItemSpec,
    LoggedSet,
    NextStage,
    Occurrence,
    PainReport,
    Performance,
    active_hold,
    find_holds,
    next_target,
    reduced_weight,
    start_weight,
    suggested_stage,
    working_weight,
)
from app.domain.schedule import calendar_week, next_occurrence
from app.models.enums import Tracking
from app.packages.training import TrainingRules

RULES = TrainingRules(target_rir=2, deload_weeks=[6])
ROW = ExerciseSpec("Row", Tracking.weight_reps, D("2.5"))
PUSH_UP = ExerciseSpec("Push-up", Tracking.bodyweight_reps, D(0))
PLANK = ExerciseSpec("Plank", Tracking.time, D(0))
ITEM = ItemSpec(sets=3, target_rir=2, rep_min=8, rep_max=12)
HOLD_ITEM = ItemSpec(sets=2, target_rir=2, seconds=30)
WEEK_3 = Occurrence(week=3)


def perf(reps, weight=60, rir=2, week=2, required=3, **extra):
    """A session: a list of reps, with one weight and RIR or a list of each."""
    n = len(reps)
    weights = weight if isinstance(weight, list) else [weight] * n
    rirs = rir if isinstance(rir, list) else [rir] * n
    sets = tuple(
        LoggedSet(None if w is None else D(str(w)), r, None, x)
        for r, w, x in zip(reps, weights, rirs, strict=True)
    )
    return Performance(object(), week, sets, required, **extra)


def held(seconds, rir=2, required=2, **extra):
    sets = tuple(LoggedSet(None, None, s, rir) for s in seconds)
    return Performance(object(), 2, sets, required, **extra)


def go(*history, item=ITEM, exercise=ROW, rules=RULES, when=WEEK_3, **extra):
    return next_target(item, exercise, history, rules, when, **extra)


# --- Double progression -----------------------------------------------------------------------


def test_never_done_has_no_target():
    assert go() is None


def test_all_sets_at_the_top_adds_one_increment_and_resets_reps():
    t = go(perf([12, 12, 12]))
    assert (t.weight, t.reps, t.sets) == (D("62.5"), 8, 3)
    assert t.reason == "+2.5 kg: every set reached 12 reps."


def test_reps_above_the_top_also_count():
    assert go(perf([14, 12, 13])).weight == D("62.5")


def test_below_the_top_keeps_the_weight_and_adds_a_rep():
    t = go(perf([11, 10, 9]))
    assert (t.weight, t.reps) == (D(60), 10)


def test_one_set_short_of_the_top_is_not_enough():
    t = go(perf([12, 12, 11]))
    assert (t.weight, t.reps) == (D(60), 12)


def test_a_fixed_rep_count_progresses_when_it_is_reached():
    item = ItemSpec(sets=2, target_rir=3, rep_min=8, rep_max=8)
    t = go(perf([8, 8], rir=3, required=2), item=item)
    assert (t.weight, t.reps) == (D("62.5"), 8)


def test_missing_sets_do_not_earn_an_increase():
    t = go(perf([12, 12]))
    assert (t.weight, t.reps) == (D(60), 12)
    assert "2 of 3 sets" in t.reason


def test_extra_sets_must_reach_the_top_too():
    assert go(perf([12, 12, 12, 9])).weight == D(60)
    assert go(perf([12, 12, 12, 12])).weight == D("62.5")


def test_mixed_weights_use_the_typical_one():
    assert working_weight([LoggedSet(D(w)) for w in (50, 55, 60)]) == D(55)
    assert working_weight([LoggedSet(D(w)) for w in (60, 50)]) == D(50)
    assert go(perf([12, 12, 12], weight=[60, 60, 50])).weight == D("62.5")


def test_units_appear_in_the_reason():
    assert go(perf([12, 12, 12]), units="lb").reason.startswith("+2.5 lb")


# --- RIR --------------------------------------------------------------------------------------


@pytest.mark.parametrize("rir", [[2, 2, 0], [0, None, 4]])
def test_failure_blocks_any_increase(rir):
    t = go(perf([12, 12, 12], rir=rir))
    assert (t.weight, t.reps) == (D(60), 12)
    assert "failure" in t.reason


def test_failure_below_the_top_does_not_add_reps_either():
    t = go(perf([10, 10, 9], rir=[2, 1, 0]))
    assert (t.weight, t.reps) == (D(60), 9)


def test_rir_below_the_target_repeats():
    t = go(perf([12, 12, 12], rir=[3, 2, 1]))
    assert (t.weight, t.reps) == (D(60), 12)
    assert "RIR 1" in t.reason


def test_the_item_can_ask_for_more_reserve():
    item = ItemSpec(sets=3, target_rir=3, rep_min=8, rep_max=12)
    assert go(perf([12, 12, 12], rir=2), item=item).weight == D(60)
    assert go(perf([12, 12, 12], rir=4), item=item).weight == D("62.5")


def test_skipped_rir_does_not_block():
    assert "RIR not logged" in go(perf([12, 12, 12], rir=None)).reason
    t = go(perf([12, 12, 12], rir=[None, 2, None]))
    assert t.weight == D("62.5") and "not logged" not in t.reason


# --- Regression -------------------------------------------------------------------------------


def test_one_miss_repeats_the_weight():
    t = go(perf([7, 6, 6]), perf([9, 9, 9], week=1))
    assert (t.weight, t.reps) == (D(60), 8)


def test_two_misses_running_cut_the_weight():
    t = go(perf([7, 6, 6]), perf([7, 7, 6], week=1))
    assert (t.weight, t.reps) == (D(55), 8)  # 7.5% of 60 is 4.5, rounded to 5
    assert t.reason.startswith("-5 kg") and "2 sessions running" in t.reason


def test_a_miss_needs_more_than_half_of_the_sets():
    two_bad_last_sets = perf([8, 8, 7])
    assert go(two_bad_last_sets, perf([8, 8, 7], week=1)).weight == D(60)
    half = perf([8, 7], required=2)
    assert go(half, half).weight == D(60)


def test_the_streak_starts_again_after_a_cut():
    history = [perf([7, 7, 7], weight=55, week=3), perf([6, 6, 6]), perf([6, 6, 6], week=1)]
    assert go(*history).weight == D(55)
    assert go(perf([7, 7, 7], weight=55, week=4), *history).weight == D("50")


def test_a_good_session_between_breaks_the_streak():
    assert go(perf([7, 7, 7]), perf([9, 9, 9]), perf([7, 7, 7])).weight == D(60)


def test_deload_and_held_sessions_do_not_count_towards_the_streak():
    miss, older = perf([7, 7, 7], week=5), perf([7, 7, 7], week=2)
    assert go(miss, perf([7, 7, 7], held=True, week=4)).weight == D(60)
    assert go(miss, perf([7, 7], is_deload=True, week=4)).weight == D(60)
    # They do not break it either.
    assert go(miss, perf([9, 9, 9], held=True, week=4), older).weight == D(55)


def test_a_miss_during_a_hold_is_not_a_regression():
    assert go(perf([5, 5, 5], held=True), perf([7, 7, 7]), perf([7, 7, 7])).weight == D(60)


def test_the_rules_set_how_many_sessions_and_how_much():
    rules = TrainingRules(regression_after_sessions=1, regression_pct=10)
    assert go(perf([5, 5, 5]), rules=rules).weight == D("52.5")


def test_reduced_weight_edges():
    assert reduced_weight(D(10), D("2.5"), 7.5) == D("7.5")  # at least one step
    assert reduced_weight(D(15), D(2), 7.5) == D(13)  # stays on the weights in use
    assert reduced_weight(D("2.5"), D("2.5"), 7.5) is None
    assert reduced_weight(D(5), D(2), 50) == D(1)
    assert go(perf([5, 5, 5], weight=2.5), perf([5, 5, 5], weight=2.5)).weight == D("2.5")


# --- Deload -----------------------------------------------------------------------------------

DELOAD = Occurrence(week=6, is_deload=True)


def test_a_deload_keeps_the_load_even_after_a_perfect_session():
    item = ItemSpec(sets=2, target_rir=2, rep_min=8, rep_max=12)
    t = go(perf([12, 12, 12], week=5), item=item, when=DELOAD)
    assert (t.weight, t.sets, t.reps) == (D(60), 2, 12)
    assert t.reason.startswith("Deload week 6")


def test_the_increase_earned_before_a_deload_comes_after_it():
    t = go(perf([12, 12], week=6, is_deload=True), perf([12, 12, 12], week=5))
    assert t.weight == D("62.5") and "before the deload" in t.reason


def test_an_easy_deload_session_earns_nothing():
    t = go(perf([12, 12], week=6, is_deload=True), perf([10, 10, 9], week=5))
    assert (t.weight, t.reps) == (D(60), 10)


def test_only_done_in_a_deload_repeats():
    t = go(perf([12, 12], is_deload=True, required=2))
    assert t.weight == D(60) and "deload" in t.reason


# --- Bodyweight, load and time ----------------------------------------------------------------


def test_bodyweight_adds_reps_but_never_past_the_range():
    t = go(perf([10, 9, 9], weight=None), exercise=PUSH_UP)
    assert (t.weight, t.reps) == (None, 10)
    t = go(perf([15, 12, 12], weight=None), exercise=PUSH_UP)
    assert (t.weight, t.reps) == (None, 12)


def test_bodyweight_at_the_top_names_the_way_forward():
    top = perf([12, 12, 12], weight=None)
    stage = NextStage("Dumbbell press", 4)
    early = go(top, exercise=PUSH_UP, next_stage=stage).reason
    assert "Dumbbell press from week 4" in early
    ready = go(top, exercise=PUSH_UP, next_stage=stage, when=Occurrence(4)).reason
    assert "move up to Dumbbell press." in ready
    assert "swap to Knee raise" in go(top, exercise=PUSH_UP, alternatives=["Knee raise"]).reason
    assert "add resistance" in go(top, exercise=PUSH_UP).reason


def test_a_loadable_bodyweight_exercise_gains_load():
    dip = ExerciseSpec("Dip", Tracking.bodyweight_reps, D("2.5"), loadable=True)
    t = go(perf([12, 12, 12], weight=None), exercise=dip)
    assert (t.weight, t.reps) == (D("2.5"), 8)
    assert go(perf([12, 12, 12], weight=2.5), exercise=dip).weight == D(5)
    miss = perf([5, 5, 5], weight=0)
    assert go(miss, miss, exercise=dip).weight == D(0)


def test_bodyweight_misses_have_no_load_to_cut():
    miss = perf([5, 5, 5], weight=None)
    t = go(miss, miss, exercise=PUSH_UP)
    assert (t.weight, t.reps) == (None, 8)


def test_a_completed_timed_hold_gains_seconds():
    t = go(held([30, 30]), item=HOLD_ITEM, exercise=PLANK)
    assert (t.seconds, t.reps, t.weight) == (35, None, None)
    assert go(held([45, 40]), item=HOLD_ITEM, exercise=PLANK).seconds == 45


def test_a_timed_hold_repeats_when_short_failed_or_incomplete():
    def seconds(p):
        return go(p, item=HOLD_ITEM, exercise=PLANK).seconds

    assert seconds(held([30, 20])) == 30
    assert seconds(held([40, 40], rir=0)) == 40
    assert seconds(held([40])) == 40


def test_sets_that_do_not_fit_the_tracking_type_are_ignored():
    assert go(held([30]), exercise=ROW) is None


# --- Pain holds -------------------------------------------------------------------------------

PAIN_RULES = TrainingRules.model_validate(
    {
        "deload_weeks": [6],
        "pain_hold": {
            "applies_to_ladder": "press",
            "during_session_above": 3,
            "next_morning_above": 0,
            "hold_weeks": 2,
        },
    }
)
MONDAY = datetime(2027, 1, 4, 17, tzinfo=UTC)


def report(week, pain=None, next_day=None):
    return PainReport(MONDAY + timedelta(weeks=week - 1), week, pain, next_day)


def test_pain_must_be_above_the_threshold():
    assert find_holds(PAIN_RULES, [report(3, pain=3, next_day=0)]) == []
    assert len(find_holds(PAIN_RULES, [report(3, pain=4)])) == 1
    assert len(find_holds(PAIN_RULES, [report(3, pain=0, next_day=1)])) == 1
    assert find_holds(PAIN_RULES, [report(3)]) == []
    assert find_holds(RULES, [report(3, pain=10)]) == []


def test_a_hold_lasts_the_stated_weeks():
    holds = find_holds(PAIN_RULES, [report(3, pain=5)])
    assert [bool(active_hold(holds, w)) for w in (3, 4, 5, 6)] == [True, True, True, False]


def test_new_pain_extends_the_hold():
    holds = find_holds(PAIN_RULES, [report(3, pain=5), report(5, next_day=2)])
    assert active_hold(holds, 7).last_week == 7


def test_only_earlier_pain_marks_a_session_as_held():
    holds = find_holds(PAIN_RULES, [report(3, pain=5)])
    assert active_hold(holds, 3, before=MONDAY + timedelta(weeks=2)) is None
    assert active_hold(holds, 3, before=MONDAY + timedelta(weeks=2, days=1)) is not None


def test_a_hold_blocks_an_earned_increase_and_explains_it():
    t = go(perf([12, 12, 12]), when=Occurrence(4, hold_reason="pain 5/10."))
    assert (t.weight, t.reps) == (D(60), 12)
    assert t.reason == "Held: pain 5/10."


def test_deload_following_a_hold_then_progress_again():
    """Pain in week 4, held in 5 and 6 (a deload), then week 7 goes by the last full session."""
    week_4 = perf([10, 10, 10], week=4)
    week_5 = perf([12, 12, 12], week=5, held=True)
    item = ItemSpec(sets=2, target_rir=2, rep_min=8, rep_max=12)
    both = Occurrence(6, is_deload=True, hold_reason="pain 5/10.")
    t = go(week_5, week_4, item=item, when=both)
    assert (t.weight, t.sets) == (D(60), 2) and "also a deload" in t.reason
    week_6 = perf([12, 12], week=6, held=True, is_deload=True)
    t = go(week_6, week_5, week_4, when=Occurrence(7))
    assert (t.weight, t.reps, t.sets) == (D("62.5"), 8, 3)


# --- Ladders ----------------------------------------------------------------------------------

STAGES = {1: 1, 2: 4, 3: 9}


def test_a_stage_is_offered_from_its_earliest_week():
    assert suggested_stage(1, STAGES, Occurrence(3), None, None) is None
    assert suggested_stage(1, STAGES, Occurrence(4), None, None) == 2
    assert suggested_stage(3, STAGES, Occurrence(19), None, None) is None
    assert suggested_stage(2, STAGES, Occurrence(9, is_deload=True), None, None) is None


def test_pain_offers_one_stage_back_only_once():
    hold = Hold(MONDAY, 5, "pain")
    assert suggested_stage(2, STAGES, Occurrence(5), hold, None) == 1
    assert suggested_stage(1, STAGES, Occurrence(5), hold, None) is None
    moved = MONDAY + timedelta(days=1)
    assert suggested_stage(2, STAGES, Occurrence(5), hold, moved) is None


def test_first_weight_after_a_move():
    assert start_weight(D(50), D("2.5")) == D(25)
    assert start_weight(D(22), D(2)) == D(10)
    assert start_weight(D(2), D("2.5")) == D("2.5")
    assert start_weight(None, D(2)) is None and start_weight(D(0), D(2)) is None


# --- Calendar ---------------------------------------------------------------------------------


def test_next_occurrence():
    start = MONDAY.date()
    wednesday = start + timedelta(days=2)
    assert next_occurrence(start, wednesday, False) == wednesday
    assert next_occurrence(start, wednesday, True) == start + timedelta(days=7)
    assert calendar_week(start, start) == 1
    assert calendar_week(start, start - timedelta(days=1)) == 0
    assert calendar_week(start, start + timedelta(weeks=30)) == 31


# --- Properties that must hold for any log ----------------------------------------------------

any_set = st.builds(
    LoggedSet,
    weight=st.integers(1, 80).map(lambda n: D("2.5") * n),
    reps=st.integers(0, 30),
    rir=st.none() | st.integers(0, 4),
)
any_performance = st.builds(
    Performance,
    session_id=st.none(),
    week=st.integers(1, 19),
    sets=st.lists(any_set, min_size=1, max_size=6).map(tuple),
    required_sets=st.integers(1, 5),
    is_deload=st.booleans(),
    held=st.booleans(),
)
any_history = st.lists(any_performance, min_size=1, max_size=6)


@given(any_history, st.sampled_from([WEEK_3, DELOAD, Occurrence(4, hold_reason="pain.")]))
def test_targets_are_always_sane(history, when):
    t = go(*history, when=when)
    basis = next((p for p in history if not p.is_deload), history[0])
    before = working_weight(basis.sets)
    assert 8 <= t.reps <= 12
    assert D(0) < t.weight <= before + D("2.5")
    assert t.reason
    if when.is_deload or when.hold_reason or any(s.rir == 0 for s in basis.sets):
        assert t.weight <= before
    if when.is_deload or when.hold_reason:
        assert t.weight == before


@given(any_history)
def test_an_increase_always_has_every_set_at_the_top(history):
    t = go(*history)
    basis = next((p for p in history if not p.is_deload), history[0])
    if t.weight > working_weight(basis.sets):
        assert all(s.reps >= 12 and s.rir in (None, 2, 3, 4) for s in basis.sets)
        assert len(basis.sets) >= basis.required_sets


@given(any_history)
def test_bodyweight_never_gains_load_or_leaves_the_range(history):
    t = go(*history, exercise=PUSH_UP)
    assert 8 <= t.reps <= 12
