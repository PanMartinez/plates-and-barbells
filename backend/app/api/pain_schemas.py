"""Bodies for the pain and injury log."""

import uuid
from datetime import date
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.models.enums import PainKind


class PainEntryPut(BaseModel):
    """Create or update an entry. Safe to send again: the id makes it idempotent."""

    kind: PainKind
    body_area: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)
    ] = Field(description="Where it is, in the user's words, such as 'Left knee'.")
    severity: int = Field(ge=0, le=10, description="0 is none, 10 is the worst.")
    started_on: date
    healed_on: date | None = Field(default=None, description="Null while it is still there.")
    note: str | None = Field(default=None, max_length=4000)

    @model_validator(mode="after")
    def _healed_later(self) -> Self:
        if self.healed_on is not None and self.healed_on < self.started_on:
            raise ValueError("healed_on is before started_on")
        return self


class PainEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: PainKind
    body_area: str
    severity: int
    started_on: date
    healed_on: date | None
    note: str | None
