"""Login, logout, the current user, and personal access tokens."""

import uuid
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select

from app.api.schemas import (
    LoginRequest,
    LoginResponse,
    TokenCreate,
    TokenCreated,
    TokenOut,
    UserOut,
)
from app.auth.deps import CurrentToken, CurrentUser, DbSession
from app.auth.rate_limit import LoginLimiter
from app.auth.security import verify_password
from app.auth.service import issue_token, revoke_token
from app.config import Settings, get_settings
from app.models import AuthToken, User
from app.models.base import utcnow
from app.models.enums import TokenKind

router = APIRouter(tags=["auth"])


def get_limiter(request: Request) -> LoginLimiter:
    limiter: LoginLimiter = request.app.state.login_limiter
    return limiter


@router.post(
    "/auth/login",
    response_model=LoginResponse,
    responses={
        401: {"description": "Wrong username or password"},
        429: {"description": "Too many failed logins"},
    },
)
def login(
    body: LoginRequest,
    request: Request,
    db: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    limiter: Annotated[LoginLimiter, Depends(get_limiter)],
) -> LoginResponse:
    client = request.client.host if request.client else "unknown"
    key = limiter.key(client, body.username)
    retry_after = limiter.retry_after(key)
    if retry_after:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many failed logins. Try again later.",
            headers={"Retry-After": str(retry_after)},
        )
    user = db.scalar(select(User).where(User.username == body.username.strip()))
    if not verify_password(user.password_hash if user else None, body.password) or user is None:
        limiter.record_failure(key)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong username or password.")
    limiter.record_success(key)
    issued = issue_token(
        db,
        user,
        TokenKind.session,
        name="login",
        lifetime=timedelta(days=settings.session_token_days),
    )
    db.commit()
    assert issued.record.expires_at is not None
    return LoginResponse(token=issued.token, expires_at=issued.record.expires_at)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(token: CurrentToken, db: DbSession) -> Response:
    revoke_token(db, token.user_id, token.id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/auth/me", response_model=UserOut)
def me(user: CurrentUser) -> User:
    return user


@router.get("/tokens", response_model=list[TokenOut], tags=["tokens"])
def list_tokens(user: CurrentUser, db: DbSession) -> list[AuthToken]:
    return list(
        db.scalars(
            select(AuthToken)
            .where(AuthToken.user_id == user.id, AuthToken.kind != TokenKind.session)
            .order_by(AuthToken.created_at.desc())
        )
    )


@router.post("/tokens", response_model=TokenCreated, status_code=201, tags=["tokens"])
def create_token(body: TokenCreate, user: CurrentUser, db: DbSession) -> TokenCreated:
    lifetime = timedelta(days=body.expires_in_days) if body.expires_in_days else None
    issued = issue_token(db, user, TokenKind(body.kind), name=body.name, lifetime=lifetime)
    db.commit()
    return TokenCreated.model_validate(
        {**TokenOut.model_validate(issued.record).model_dump(), "token": issued.token}
    )


@router.delete("/tokens/{token_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["tokens"])
def delete_token(token_id: uuid.UUID, user: CurrentUser, db: DbSession) -> Response:
    record = db.get(AuthToken, token_id)
    if record is None or record.user_id != user.id or record.kind == TokenKind.session:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such token.")
    record.revoked_at = record.revoked_at or utcnow()
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
