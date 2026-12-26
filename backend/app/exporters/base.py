"""The exporter interface. Phase 2 adds a FIT exporter for Garmin Connect behind the same shape."""

import uuid
from dataclasses import dataclass
from typing import Any, Protocol

from sqlalchemy.orm import Session


class ExportNotFoundError(LookupError):
    """The thing to export does not exist for this user."""


@dataclass(frozen=True)
class ExportFile:
    filename: str
    media_type: str
    content: bytes


class Exporter(Protocol):
    name: str
    media_type: str

    def export(self, db: Session, user_id: uuid.UUID, **params: Any) -> ExportFile: ...
