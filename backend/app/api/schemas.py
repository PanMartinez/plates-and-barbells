"""Request and response bodies of the HTTP API."""

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.importers.preview import ImportPreview
from app.packages.common import IssueModel


class ApiModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class LoginResponse(BaseModel):
    token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105 - a scheme name, not a secret
    expires_at: datetime


class UserOut(ApiModel):
    id: uuid.UUID
    username: str
    timezone: str


class TokenCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100, examples=["Claude connector"])
    kind: Literal["personal", "connector"] = Field(
        default="personal",
        description="personal: the whole API, for scripts. connector: only the MCP server.",
    )
    expires_in_days: int | None = Field(
        default=None, ge=1, le=3650, description="Omit for a token that does not expire."
    )


class TokenOut(ApiModel):
    id: uuid.UUID
    kind: Literal["personal", "connector"]
    name: str
    display_prefix: str
    created_at: datetime
    last_used_at: datetime | None
    expires_at: datetime | None
    revoked_at: datetime | None


class TokenCreated(TokenOut):
    token: str = Field(description="Shown once. Only its hash is stored.")


class ValidationReport(BaseModel):
    valid: bool
    format: str | None
    version_in: int | None = Field(description="Version of the uploaded package.")
    version_current: int | None
    migrated: bool = Field(description="True when an older version was upgraded on import.")
    errors: list[IssueModel]
    warnings: list[IssueModel]
    preview: ImportPreview | None
    summary: dict[str, dict[str, int]] = Field(default_factory=dict)


class ImportResult(BaseModel):
    report: ValidationReport
    id: uuid.UUID = Field(description="Id of the program or meal plan that was imported.")


class ProgramOut(ApiModel):
    id: uuid.UUID
    key: str
    name: str
    description: str | None
    start_date: date
    weeks: int
    units: str
    is_active: bool


class MealPlanOut(ApiModel):
    id: uuid.UUID
    key: str
    name: str
    description: str | None
    is_active: bool


class Problem(BaseModel):
    detail: Any
