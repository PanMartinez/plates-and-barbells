"""Issuing, checking and revoking tokens; creating the Phase 1 user."""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.security import hash_password, hash_token, new_token
from app.models import AuthToken, User
from app.models.base import utcnow
from app.models.enums import TokenKind

# Write last_used_at at most this often, so ordinary requests do not each cause a write.
TOUCH_INTERVAL = timedelta(minutes=5)


@dataclass
class IssuedToken:
    token: str
    record: AuthToken


def issue_token(
    db: Session,
    user: User,
    kind: TokenKind,
    name: str = "",
    lifetime: timedelta | None = None,
) -> IssuedToken:
    secret = new_token(kind)
    record = AuthToken(
        user_id=user.id,
        kind=kind,
        name=name,
        token_hash=hash_token(secret),
        display_prefix=secret[:10],
        expires_at=utcnow() + lifetime if lifetime else None,
    )
    db.add(record)
    db.flush()
    return IssuedToken(secret, record)


def resolve_token(
    db: Session, secret: str, session_lifetime: timedelta, now: datetime | None = None
) -> AuthToken | None:
    """Return the live token for a secret, renewing a login token's expiry as it is used."""
    now = now or utcnow()
    record = db.scalar(select(AuthToken).where(AuthToken.token_hash == hash_token(secret)))
    if record is None or record.revoked_at is not None:
        return None
    if record.expires_at is not None and record.expires_at <= now:
        return None
    if record.last_used_at is None or now - record.last_used_at >= TOUCH_INTERVAL:
        record.last_used_at = now
        if record.kind == TokenKind.session:
            record.expires_at = now + session_lifetime
        db.commit()
    return record


def revoke_token(db: Session, user_id: uuid.UUID, token_id: uuid.UUID) -> bool:
    record = db.get(AuthToken, token_id)
    if record is None or record.user_id != user_id:
        return False
    if record.revoked_at is None:
        record.revoked_at = utcnow()
    return True


def ensure_initial_user(
    db: Session, username: str | None, password: str | None, timezone: str
) -> User | None:
    """Create the single Phase 1 user from settings if there is no user yet."""
    existing = db.scalar(select(User).limit(1))
    if existing is not None:
        return existing
    if not username or not password:
        return None
    user = User(username=username.strip(), password_hash=hash_password(password), timezone=timezone)
    db.add(user)
    db.flush()
    return user
