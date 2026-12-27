"""Bodies for the workout endpoints: today, workout plans, sessions and sets."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.enums import (
    NoteSource,
    SessionStatus,
    SetType,
    Soreness,
    TargetSource,
    TargetStatus,
    Tracking,
    Weekday,
)


class ApiModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ExerciseBrief(ApiModel):
    id: uuid.UUID
    key: str
    name: str
    muscle_group: str
    equipment: str
    tracking: Tracking
    unilateral: bool
    increment: float
    loadable: bool
    note: str | None = None


class ExerciseOut(ExerciseBrief):
    """Everything a plan package holds about an exercise."""

    garmin_category: str | None = None
    garmin_name: str | None = None


class TemplateBrief(ApiModel):
    id: uuid.UUID
    key: str
    name: str
    weekday: Weekday | None
    optional: bool


class ProgramBrief(BaseModel):
    id: uuid.UUID
    key: str
    name: str
    units: str
    week: int
    weeks: int
    is_deload: bool
    started: bool = Field(description="False before the program's start date.")


class PainCheck(BaseModel):
    """The question asked on a later day about the last session, if the plan's pain rule uses it."""

    session_id: uuid.UUID
    template_name: str
    date: date
    ladder: str = Field(description="Name of the ladder the pain rule holds.")


class TargetReview(BaseModel):
    template: TemplateBrief
    proposed: int = Field(description="Targets waiting to be accepted.")


class TodayOut(BaseModel):
    date: date
    program: ProgramBrief | None
    suggested: TemplateBrief | None = Field(description="What the Start button starts.")
    scheduled: TemplateBrief | None
    catch_up: list[TemplateBrief]
    next_up: TemplateBrief | None
    done_today: list[TemplateBrief]
    templates: list[TemplateBrief] = Field(description="Every workout, to start any by hand.")
    in_progress_session_id: uuid.UUID | None
    pain_check: PainCheck | None = None
    reviews: list[TargetReview] = Field(default_factory=list)


class SetOut(ApiModel):
    id: uuid.UUID
    session_id: uuid.UUID
    template_item_id: uuid.UUID | None
    exercise_id: uuid.UUID
    set_number: int
    set_type: SetType
    weight: float | None
    reps: int | None
    seconds: int | None
    rir: int | None
    performed_at: datetime


class LastPerformance(BaseModel):
    session_id: uuid.UUID
    date: date
    exercise_id: uuid.UUID
    sets: list[SetOut] = Field(description="Working sets only, in order.")


class TargetOut(ApiModel):
    id: uuid.UUID
    exercise_id: uuid.UUID
    weight: float | None
    sets: int
    reps: int | None
    seconds: int | None
    status: TargetStatus
    source: TargetSource
    reason: str


class LadderStageOut(BaseModel):
    stage: int
    exercise: ExerciseBrief
    earliest_week: int
    optional: bool
    note: str | None
    available: bool = Field(description="True once the program week reaches earliest_week.")


class LadderMove(BaseModel):
    """A stage change to offer. It happens only when the user confirms it."""

    stage: int
    exercise: ExerciseBrief
    weight: float | None = Field(description="Suggested first weight, editable.")
    reason: str


class LadderOut(BaseModel):
    id: uuid.UUID
    key: str
    name: str
    note: str | None
    current_stage: int
    stages: list[LadderStageOut]
    move: LadderMove | None = None


class SwapOut(BaseModel):
    """An accepted target for another exercise than the plan's, for the next time only."""

    exercise: ExerciseBrief
    last_time: LastPerformance | None


class SuggestionOut(TargetOut):
    """A target proposed by an AI. It has no effect until the user accepts it."""

    exercise: ExerciseBrief
    is_swap: bool = Field(description="True when it asks for another exercise than the plan's.")


class ItemPlan(BaseModel):
    item_id: uuid.UUID
    key: str
    position: int
    exercise: ExerciseBrief = Field(description="For a ladder: the current stage's exercise.")
    ladder: LadderOut | None
    planned_sets: int
    sets: int = Field(description="Sets this week, after set overrides and deloads.")
    rep_min: int | None
    rep_max: int | None
    seconds: int | None
    rest_seconds: int = Field(description="Rest after each set. 0 means no rest timer.")
    target_rir: int
    per_side: bool
    note: str | None
    alternatives: list[ExerciseBrief]
    target: TargetOut | None
    swap: SwapOut | None = None
    suggestion: SuggestionOut | None = None
    last_time: LastPerformance | None


class WorkoutPlan(BaseModel):
    template: TemplateBrief
    program: ProgramBrief
    warmup: list[dict[str, str]]
    items: list[ItemPlan]
    pain_hold: str | None = Field(default=None, description="Why loads are held, if they are.")
    soreness_groups: list[str] = Field(
        default_factory=list, description="Muscle groups of the last session, for the report."
    )


class SessionPut(BaseModel):
    """Create or update a session. Safe to send again: the id makes it idempotent."""

    template_id: uuid.UUID | None = None
    started_at: datetime
    ended_at: datetime | None = None
    status: SessionStatus = SessionStatus.in_progress

    @model_validator(mode="after")
    def _times(self) -> "SessionPut":
        if self.started_at.tzinfo is None or (self.ended_at and self.ended_at.tzinfo is None):
            raise ValueError("timestamps need a time zone, for example 2027-01-04T17:00:00Z")
        if self.ended_at is not None and self.ended_at < self.started_at:
            raise ValueError("ended_at is before started_at")
        return self


class ReportPut(BaseModel):
    """The post-workout report. Safe to send again: it replaces the previous answers."""

    pain: int | None = Field(
        default=None, ge=0, le=10, description="Pain during the session. Optional."
    )
    effort: int = Field(ge=1, le=5)
    energy: int = Field(ge=1, le=5)
    sleep: int = Field(ge=1, le=5)
    soreness: dict[str, Soreness] = Field(
        default_factory=dict, max_length=30, description="By muscle group."
    )
    note: str | None = Field(default=None, max_length=4000)


class ReportOut(ApiModel):
    pain: int | None
    effort: int | None
    energy: int | None
    sleep: int | None
    soreness: dict[str, Soreness]
    note: str | None
    pain_next_day: int | None
    pain_next_day_at: datetime | None


class PainNextDayPut(BaseModel):
    pain: int | None = Field(ge=0, le=10, description="Null when the question is skipped.")


class TargetPut(BaseModel):
    """The user's own target for an item's current exercise."""

    weight: Decimal | None = Field(default=None, ge=0, le=1000, decimal_places=2)
    sets: int = Field(ge=1, le=20)
    reps: int | None = Field(default=None, ge=1, le=100)
    seconds: int | None = Field(default=None, ge=1, le=3600)

    @model_validator(mode="after")
    def _reps_or_seconds(self) -> "TargetPut":
        if (self.reps is None) == (self.seconds is None):
            raise ValueError("give exactly one of reps or seconds")
        return self


class TargetsAccept(BaseModel):
    ids: list[uuid.UUID] = Field(
        min_length=1, max_length=100, description="The targets that were shown to the user."
    )


class TargetsDismiss(TargetsAccept):
    pass


class StagePut(BaseModel):
    stage: int = Field(ge=1, le=50)
    weight: Decimal | None = Field(
        default=None, ge=0, le=1000, decimal_places=2, description="First weight at the new stage."
    )


class LadderStageSet(BaseModel):
    id: uuid.UUID
    current_stage: int


class NoteOut(ApiModel):
    id: uuid.UUID
    source: NoteSource
    body: str
    created_at: datetime


class SessionOut(ApiModel):
    id: uuid.UUID
    template_id: uuid.UUID | None
    template_name: str
    program_id: uuid.UUID | None
    program_week: int
    started_at: datetime
    ended_at: datetime | None
    status: SessionStatus
    sets: list[SetOut]
    exercises: list[ExerciseBrief]
    report: ReportOut | None
    notes: list[NoteOut]


class SessionSummary(ApiModel):
    id: uuid.UUID
    template_id: uuid.UUID | None
    template_name: str
    program_week: int
    started_at: datetime
    ended_at: datetime | None
    status: SessionStatus
    set_count: int


class SetPut(BaseModel):
    """Create or update one set. Safe to send again: the id makes it idempotent."""

    exercise_id: uuid.UUID
    template_item_id: uuid.UUID | None = None
    set_number: int = Field(ge=1, le=50)
    set_type: SetType = SetType.working
    weight: Decimal | None = Field(default=None, ge=0, le=1000, decimal_places=2)
    reps: int | None = Field(default=None, ge=0, le=200)
    seconds: int | None = Field(default=None, ge=0, le=36000)
    rir: int | None = Field(default=None, ge=0, le=4, description="4 means 4 or more.")
    performed_at: datetime

    @model_validator(mode="after")
    def _something_done(self) -> "SetPut":
        if self.reps is None and self.seconds is None:
            raise ValueError("give reps or seconds")
        if self.performed_at.tzinfo is None:
            raise ValueError("performed_at needs a time zone")
        return self
