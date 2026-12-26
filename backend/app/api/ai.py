"""For working with an AI by copy and paste, and the authoring guide."""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, HTTPException, Response, status

from app.api.ai_schemas import AiTargetsCheck, AnalysisOut
from app.auth.deps import CurrentUser, DbSession
from app.config import Settings, get_settings
from app.models.base import utcnow
from app.services import ai, targets
from app.services import workouts as svc

router = APIRouter(tags=["ai"])

Reply = Annotated[
    dict[str, Any], Body(description="The AI's answer: { workout, targets: [...], note }.")
]


@router.get("/authoring-guide", response_class=Response)
def authoring_guide(settings: Annotated[Settings, Depends(get_settings)]) -> Response:
    """How to write plan packages, for an AI model. Public, like the JSON Schemas."""
    return Response(
        settings.authoring_guide.read_text(encoding="utf-8"),
        media_type="text/markdown; charset=utf-8",
    )


@router.get("/sessions/{session_id}/analysis", response_model=AnalysisOut)
def session_analysis(session_id: uuid.UUID, user: CurrentUser, db: DbSession) -> AnalysisOut:
    """The workout, the rules and the next targets as one document to paste into an AI."""
    data = ai.analysis(db, user, svc.get_session(db, user, session_id), utcnow())
    db.commit()  # reading a plan also brings its targets up to date
    return AnalysisOut(data=data)


def _check(db: DbSession, user: CurrentUser, session_id: uuid.UUID, body: Reply) -> Any:
    session = svc.get_session(db, user, session_id)
    template = ai.session_template(db, session)
    return session, ai.check_targets(db, user, body, template.program, utcnow())


@router.post("/sessions/{session_id}/ai-targets/check", response_model=AiTargetsCheck)
def check_ai_targets(
    session_id: uuid.UUID, body: Reply, user: CurrentUser, db: DbSession
) -> AiTargetsCheck:
    """Step 1 of pasting an answer: check it and show what it would change."""
    _, checked = _check(db, user, session_id, body)
    db.commit()
    return checked.check


@router.post("/sessions/{session_id}/ai-targets", status_code=status.HTTP_204_NO_CONTENT)
def apply_ai_targets(
    session_id: uuid.UUID, body: Reply, user: CurrentUser, db: DbSession
) -> Response:
    """Step 2: the user has seen the changes and accepts them."""
    session, checked = _check(db, user, session_id, body)
    if not checked.check.valid:
        db.rollback()
        first = checked.check.errors[0]
        raise HTTPException(status.HTTP_409_CONFLICT, f"{first.path}: {first.message}")
    targets.accept_targets(db, user, ai.store_suggestions(db, user, checked))
    if checked.check.note and checked.check.note.strip():
        ai.add_note(db, user, session, checked.check.note)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
