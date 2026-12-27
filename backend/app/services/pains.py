"""The pain and injury log: a plain record, separate from workouts and targets."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.pain_schemas import PainEntryPut
from app.models import PainEntry, User
from app.services.common import NotFoundError


def list_entries(db: Session, user: User) -> list[PainEntry]:
    """Open entries first, then the newest."""
    return list(
        db.scalars(
            select(PainEntry)
            .where(PainEntry.user_id == user.id)
            .order_by(
                PainEntry.healed_on.is_not(None),
                PainEntry.started_on.desc(),
                PainEntry.created_at.desc(),
            )
        )
    )


def put_entry(db: Session, user: User, entry_id: uuid.UUID, body: PainEntryPut) -> PainEntry:
    entry = db.get(PainEntry, entry_id)
    if entry is not None and entry.user_id != user.id:
        raise NotFoundError("pain entry")
    if entry is None:
        entry = PainEntry(id=entry_id, user_id=user.id)
        db.add(entry)
    for name, value in body.model_dump().items():
        setattr(entry, name, value)
    entry.note = body.note or None
    db.flush()
    return entry


def delete_entry(db: Session, user: User, entry_id: uuid.UUID) -> None:
    """Idempotent: deleting an entry that is already gone succeeds."""
    entry = db.get(PainEntry, entry_id)
    if entry is not None and entry.user_id == user.id:
        db.delete(entry)
        db.flush()
