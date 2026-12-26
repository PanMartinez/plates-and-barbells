"""The preview returned by the validate step of an import."""

from typing import Literal

from pydantic import BaseModel, Field

Action = Literal["create", "update", "unchanged", "delete"]


class PreviewChange(BaseModel):
    entity: str = Field(description="exercise, program, ladder, workout, item, recipe, ...")
    key: str
    name: str
    action: Action
    matched_by: Literal["id", "name"] | None = Field(
        default=None, description="How an existing record was found, for updates."
    )
    details: list[str] = Field(default_factory=list)


class ImportPreview(BaseModel):
    format: str
    target_key: str = Field(description="Key the program or meal plan will have after import.")
    target_name: str
    action: Literal["create", "update", "copy"]
    will_activate: bool
    changes: list[PreviewChange] = Field(default_factory=list)
    clashes: list[str] = Field(
        default_factory=list,
        description="Plain-language notes about existing data the import touches.",
    )

    def summary(self) -> dict[str, dict[str, int]]:
        out: dict[str, dict[str, int]] = {}
        for change in self.changes:
            bucket = out.setdefault(change.entity, {})
            bucket[change.action] = bucket.get(change.action, 0) + 1
        return out
