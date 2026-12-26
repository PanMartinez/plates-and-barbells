"""Published JSON Schemas for the plan packages."""

from typing import Any

from app.packages.migrations import CURRENT_VERSION
from app.packages.validation import PACKAGE_MODELS

DIALECT = "https://json-schema.org/draft/2020-12/schema"


def schema_path(fmt: str, version: int) -> str:
    return f"/schemas/{fmt}/v{version}.json"


def package_schema(fmt: str, base_url: str) -> dict[str, Any]:
    """The JSON Schema of the current version of a package format."""
    model = PACKAGE_MODELS[fmt]
    version = CURRENT_VERSION[fmt]
    schema = model.model_json_schema()
    return {
        "$schema": DIALECT,
        "$id": base_url.rstrip("/") + schema_path(fmt, version),
        **schema,
        "x-checked-on-import": (
            "Beyond this schema, import also checks that every id is unique and every reference "
            "(exercise, ladder, recipe, shopping_item) points at something in the same package."
        ),
    }
