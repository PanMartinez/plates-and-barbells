"""Bodies for the workout endpoints: today, workout plans, sessions and sets."""

import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.enums import SessionStatus, SetType, TargetSource, TargetStatus, Tracking, Weekday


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


class LadderOut(BaseModel):
    id: uuid.UUID
    key: str
    name: str
    note: str | None
    current_stage: int
    stages: list[LadderStageOut]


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
    target_rir: int
    per_side: bool
    note: str | None
    alternatives: list[ExerciseBrief]
    target: TargetOut | None
    last_time: LastPerformance | None


class WorkoutPlan(BaseModel):
    template: TemplateBrief
    program: ProgramBrief
    warmup: list[dict[str, str]]
    items: list[ItemPlan]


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
