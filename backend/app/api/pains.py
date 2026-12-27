"""Endpoints for the pain and injury log. Writes are PUTs by client ids, like sets."""

import uuid

from fastapi import APIRouter, Response

from app.api.pain_schemas import PainEntryOut, PainEntryPut
from app.auth.deps import CurrentUser, DbSession
from app.models import PainEntry
from app.services import pains as svc

router = APIRouter(prefix="/pains", tags=["pains"])


@router.get("", response_model=list[PainEntryOut])
def list_pains(user: CurrentUser, db: DbSession) -> list[PainEntry]:
    """Every entry: open ones first, then the newest."""
    return svc.list_entries(db, user)


@router.put("/{entry_id}", response_model=PainEntryOut)
def put_pain(
    entry_id: uuid.UUID, body: PainEntryPut, user: CurrentUser, db: DbSession
) -> PainEntry:
    entry = svc.put_entry(db, user, entry_id, body)
    db.commit()
    return entry


@router.delete("/{entry_id}", status_code=204)
def delete_pain(entry_id: uuid.UUID, user: CurrentUser, db: DbSession) -> Response:
    svc.delete_entry(db, user, entry_id)
    db.commit()
    return Response(status_code=204)
