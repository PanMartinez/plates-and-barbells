"""The training-plan package, format version 2.

Version 1 (the original training-plan.json) is accepted and migrated on import; see
app.packages.migrations.
"""

from datetime import date
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from app.models.enums import LadderAdvance, Progression, Tracking, Units, Weekday
from app.models.training import DEFAULT_REST_SECONDS
from app.packages.common import Key, Name, Number, PackageModel, Text

TRAINING_FORMAT = "training-plan"
TRAINING_VERSION = 2

Week = Annotated[int, Field(ge=1, le=104)]
Rir = Annotated[int, Field(ge=0, le=4, description="Reps in reserve. 4 means 4 or more.")]
Pain = Annotated[int, Field(ge=0, le=10)]


class SetOverride(PackageModel):
    """Changes the number of sets of matching items from a given week."""

    from_week: Week = Field(description="First program week the override applies to.")
    until_week: Week | None = Field(
        default=None, description="Last week it applies to, inclusive. Omit for 'to the end'."
    )
    muscle_groups: list[str] = Field(
        default_factory=list, description="Applies to items whose exercise has one of these."
    )
    exercises: list[Key] = Field(
        default_factory=list, description="Applies to items using one of these exercise ids."
    )
    sets: int = Field(ge=1, le=20, description="Number of working sets while it applies.")

    @model_validator(mode="after")
    def _has_selector(self) -> Self:
        if not self.muscle_groups and not self.exercises:
            raise ValueError("give muscle_groups or exercises (or both) to say what it applies to")
        if self.until_week is not None and self.until_week < self.from_week:
            raise ValueError("until_week must not be before from_week")
        return self


class PainHold(PackageModel):
    """When pain is reported above a threshold, every exercise in a ladder holds its load."""

    applies_to_ladder: Key = Field(description="Id of the ladder whose load is held.")
    during_session_above: Pain = Field(
        description="Hold if the post-workout pain score (0-10) is above this."
    )
    next_morning_above: Pain | None = Field(
        default=None,
        description="Hold if the next-day pain score (0-10) is above this. Omit to ignore it.",
    )
    hold_weeks: int = Field(ge=1, le=12, description="How many weeks the load is held.")


class TrainingRules(PackageModel):
    """Settings for the progression engine."""

    target_rir: Rir = Field(default=2, description="Reps in reserve to stop each set at.")
    progression: Progression = Field(
        default=Progression.double,
        description="double: add reps up to the top of the range, then add one increment.",
    )
    deload_weeks: list[Week] = Field(
        default_factory=list, description="Weeks with fewer sets, the same load and no increases."
    )
    deload_set_reduction: int = Field(
        default=1, ge=0, le=10, description="Sets removed per item in a deload week (min 1 left)."
    )
    set_overrides: list[SetOverride] = Field(default_factory=list)
    pain_hold: PainHold | None = None
    regression_pct: Number = Field(
        default=7.5,
        gt=0,
        le=50,
        description="Weight cut, in percent, after missing the bottom of the rep range "
        "in regression_after_sessions sessions running. Rounded down to the increment.",
    )
    regression_after_sessions: int = Field(default=2, ge=1, le=10)
    seconds_increment: int = Field(
        default=5, ge=0, le=120, description="Seconds added to a timed hold that was completed."
    )
    avoid: list[Text] = Field(
        default_factory=list, description="Exercises left out on purpose. Informational only."
    )

    @model_validator(mode="after")
    def _unique_deloads(self) -> Self:
        if len(set(self.deload_weeks)) != len(self.deload_weeks):
            raise ValueError("deload_weeks contains the same week twice")
        return self


class WarmupItem(PackageModel):
    name: Name
    prescription: Text | None = Field(default=None, examples=["2 x 15"])


class ExerciseDef(PackageModel):
    id: Key
    name: Name
    muscle_group: Key = Field(
        description="Lowercase group used by set overrides and soreness questions.",
        examples=["chest", "back", "legs", "shoulders", "arms", "core"],
    )
    equipment: Key = Field(examples=["barbell", "dumbbell", "cable", "machine", "bodyweight"])
    tracking: Tracking = Field(
        description="weight_reps: load and reps. bodyweight_reps: reps only. time: seconds."
    )
    unilateral: bool = Field(default=False, description="Worked one side at a time.")
    increment: Number = Field(
        default=0,
        ge=0,
        le=50,
        description="Smallest load step in the plan's units. 0 for unloaded exercises.",
    )
    loadable: bool = Field(
        default=False,
        description="A bodyweight exercise that can take added load (vest, plate, band).",
    )
    note: Text | None = None
    garmin_category: str | None = Field(default=None, max_length=64)
    garmin_name: str | None = Field(default=None, max_length=64)


class LadderStageDef(PackageModel):
    stage: int = Field(ge=1, le=50, description="Stage number; stages are numbered 1, 2, 3...")
    earliest_week: Week = Field(default=1, description="First week this stage may be chosen.")
    exercise: Key = Field(description="Exercise id used at this stage.")
    optional: bool = False
    note: Text | None = None


class LadderDef(PackageModel):
    id: Key
    name: Name
    advance: LadderAdvance = Field(
        default=LadderAdvance.manual,
        description="manual: the app suggests a move, the user confirms it.",
    )
    note: Text | None = None
    stages: list[LadderStageDef] = Field(min_length=1)


class ItemDef(PackageModel):
    """One slot of a workout. Give exactly one of exercise or ladder, and of reps or seconds."""

    id: Key | None = Field(
        default=None,
        description="Stable id within the workout. Defaults to the exercise or ladder id "
        "(with _2, _3... when it repeats). Keeps targets across re-imports.",
    )
    exercise: Key | None = None
    ladder: Key | None = None
    sets: int = Field(ge=1, le=20)
    reps: tuple[int, int] | None = Field(
        default=None,
        description="Rep range [low, high]. Equal numbers mean a fixed count.",
        examples=[[8, 12], [10, 10]],
    )
    seconds: int | None = Field(default=None, ge=1, le=3600, description="For timed holds.")
    rest_seconds: int = Field(
        default=DEFAULT_REST_SECONDS,
        ge=0,
        le=900,
        description="Rest after each set, in seconds. 0 means no rest timer.",
    )
    rir: Rir | None = Field(default=None, description="Overrides rules.target_rir for this item.")
    per_side: bool = Field(default=False, description="Prescription is for each side.")
    alternatives: list[Key] = Field(
        default_factory=list, description="Exercise ids that may be swapped in."
    )
    note: Text | None = None

    @model_validator(mode="after")
    def _one_of_each(self) -> Self:
        if (self.exercise is None) == (self.ladder is None):
            raise ValueError("give exactly one of exercise or ladder")
        if (self.reps is None) == (self.seconds is None):
            raise ValueError("give exactly one of reps or seconds")
        if self.reps is not None:
            low, high = self.reps
            if low < 1 or high > 100 or low > high:
                raise ValueError("reps must be [low, high] with 1 <= low <= high <= 100")
        return self

    @property
    def ref(self) -> str:
        return self.exercise or self.ladder or ""


class WorkoutDef(PackageModel):
    id: Key
    name: Name
    weekday: Weekday | None = Field(default=None, description="Suggested day: mon ... sun.")
    optional: bool = False
    items: list[ItemDef] = Field(min_length=1)

    def item_keys(self) -> list[str]:
        """Each item's stable key: its id, or the exercise/ladder id made unique."""
        keys: list[str] = []
        used = {i.id for i in self.items if i.id}
        counts: dict[str, int] = {}
        for item in self.items:
            if item.id:
                keys.append(item.id)
                continue
            base = item.ref
            counts[base] = counts.get(base, 0) + 1
            key = base if counts[base] == 1 else f"{base}_{counts[base]}"
            while key in used:
                counts[base] += 1
                key = f"{base}_{counts[base]}"
            used.add(key)
            keys.append(key)
        return keys


class TrainingPlanPackage(PackageModel):
    """A complete training plan: rules, exercise library entries, ladders and workouts."""

    format: Literal["training-plan"]
    version: Literal[2]
    id: Key = Field(description="Stable id of the program. Re-importing the same id updates it.")
    name: Name
    description: Text | None = None
    start_date: date = Field(description="First day of week 1, as YYYY-MM-DD. Usually a Monday.")
    weeks: Week
    units: Units = Units.kg
    rules: TrainingRules = Field(default_factory=TrainingRules)
    warmup: list[WarmupItem] = Field(default_factory=list)
    exercises: list[ExerciseDef] = Field(min_length=1)
    ladders: list[LadderDef] = Field(default_factory=list)
    workouts: list[WorkoutDef] = Field(min_length=1)
