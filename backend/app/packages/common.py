"""Building blocks shared by both plan-package formats."""

import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, StringConstraints

KEY_PATTERN = r"^[a-z0-9][a-z0-9_]*$"

Key = Annotated[
    str,
    StringConstraints(pattern=KEY_PATTERN, min_length=1, max_length=64),
    Field(
        description="Stable snake_case id: lowercase letters, digits and underscores, "
        "starting with a letter or digit, at most 64 characters.",
        examples=["incline_db_press"],
    ),
]


def _compact_number(value: float) -> float | int:
    return int(value) if float(value).is_integer() else value


Number = Annotated[float, PlainSerializer(_compact_number, return_type=float | int)]

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class PackageModel(BaseModel):
    """Unknown fields are rejected, so a misspelt field is an error and never silently lost."""

    model_config = ConfigDict(extra="forbid")


class IssueModel(BaseModel):
    path: str = Field(description="Where the problem is, for example workouts[0].items[2].reps")
    message: str
    fix: str | None = Field(default=None, description="How to fix it")
    severity: Literal["error", "warning"] = "error"


def slugify(value: str, max_length: int = 64) -> str:
    """Make a snake_case key from free text. Always returns a valid key."""
    slug = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    return slug[:max_length].rstrip("_") or "plan"


def format_path(loc: tuple[int | str, ...]) -> str:
    """('workouts', 0, 'items', 2, 'reps') -> 'workouts[0].items[2].reps'."""
    out = ""
    for part in loc:
        if isinstance(part, int):
            out += f"[{part}]"
        else:
            out += f".{part}" if out else str(part)
    return out or "(package)"
