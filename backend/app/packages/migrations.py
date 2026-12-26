"""Upgrade older plan packages to the current format version.

Each step takes the raw JSON of version N and returns version N + 1. Steps never raise on
unexpected shapes: they change what they recognise and leave the rest for validation to report.
To add version 3, write a 2 -> 3 step and register it below.
"""

import copy
from collections.abc import Callable
from typing import Any

from app.packages.common import slugify

Raw = dict[str, Any]
Step = Callable[[Raw], Raw]


def _training_1_to_2(data: Raw) -> Raw:
    """v2: program id; exercise increment_kg is renamed increment (unit comes from units)."""
    if "id" not in data and isinstance(data.get("name"), str):
        data["id"] = slugify(data["name"])
    for exercise in data.get("exercises") or []:
        if isinstance(exercise, dict) and "increment_kg" in exercise:
            exercise.setdefault("increment", exercise.pop("increment_kg"))
    data["version"] = 2
    return data


def _meal_1_to_2(data: Raw) -> Raw:
    """v2: meal plan id; ingredients may name the shopping_item they are bought as."""
    if "id" not in data and isinstance(data.get("name"), str):
        data["id"] = slugify(data["name"])
    data["version"] = 2
    return data


MIGRATIONS: dict[str, dict[int, Step]] = {
    "training-plan": {1: _training_1_to_2},
    "meal-plan": {1: _meal_1_to_2},
}
CURRENT_VERSION: dict[str, int] = {"training-plan": 2, "meal-plan": 2}


def migrate(data: Raw, fmt: str) -> tuple[Raw, int]:
    """Return a migrated copy of data and the version it started at."""
    out = copy.deepcopy(data)
    start = out.get("version")
    if not isinstance(start, int) or isinstance(start, bool):
        return out, -1
    version = start
    steps = MIGRATIONS[fmt]
    while version < CURRENT_VERSION[fmt] and version in steps:
        out = steps[version](out)
        version += 1
    return out, start
