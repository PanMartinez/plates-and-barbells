"""What an AI sends: targets for a workout's next time, through the MCP server or pasted."""

import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.api.workout_schemas import ExerciseBrief, TargetOut, TemplateBrief
from app.packages.common import IssueModel


class AiTarget(BaseModel):
    """The next target of one item. Give reps or seconds, whichever the item uses."""

    model_config = ConfigDict(extra="forbid")

    item: str = Field(description="The item's id within the workout, for example main_press.")
    exercise: str | None = Field(
        default=None,
        description="Only to swap: id of another exercise to do instead, for the next time only.",
    )
    weight: float | None = Field(
        default=None,
        ge=0,
        le=1000,
        description="In the plan's units. For a bodyweight exercise: the added load. "
        "Omit if there is no load, or to let the user find a starting weight.",
    )
    sets: int = Field(ge=1, le=20, description="Working sets.")
    reps: int | None = Field(
        default=None, ge=1, le=100, description="Per set, within the item's rep range."
    )
    seconds: int | None = Field(default=None, ge=1, le=3600, description="For timed items.")
    reason: str = Field(
        min_length=1, max_length=1000, description="Why, in one or two plain sentences."
    )

    @model_validator(mode="after")
    def _reps_or_seconds(self) -> "AiTarget":
        if (self.reps is None) == (self.seconds is None):
            raise ValueError("give exactly one of reps or seconds")
        return self


class AiTargets(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workout: str = Field(description="The workout's id, for example gym_a.")
    targets: list[AiTarget] = Field(min_length=1, max_length=50)
    note: str | None = Field(
        default=None, max_length=4000, description="A short analysis, kept with the workout."
    )


class TargetChange(BaseModel):
    """One line of the diff between the current target and the AI's."""

    item_id: uuid.UUID
    item: str
    current: TargetOut | None
    current_exercise: ExerciseBrief
    new: AiTarget
    new_exercise: ExerciseBrief


class AiTargetsCheck(BaseModel):
    valid: bool
    errors: list[IssueModel]
    template: TemplateBrief | None = None
    units: str = "kg"
    changes: list[TargetChange] = Field(default_factory=list)
    note: str | None = None


class AnalysisOut(BaseModel):
    """Everything an AI without a connector needs to analyse one workout."""

    data: dict[str, Any]
