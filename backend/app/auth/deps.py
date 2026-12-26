"""FastAPI dependencies: the current user from the Authorization header."""

from datetime import timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.auth.service import resolve_token
from app.config import Settings, get_settings
from app.db import get_db
from app.models import AuthToken, User
from app.models.enums import TokenKind

_bearer = HTTPBearer(auto_error=False, description="A login token or a personal access token.")

DbSession = Annotated[Session, Depends(get_db)]


def current_token(
    db: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> AuthToken:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Missing bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    record = resolve_token(db, credentials.credentials, timedelta(days=settings.session_token_days))
    if record is None or record.kind == TokenKind.connector:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Invalid or expired token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return record


CurrentToken = Annotated[AuthToken, Depends(current_token)]


def current_user(token: CurrentToken) -> User:
    return token.user


CurrentUser = Annotated[User, Depends(current_user)]
