"""Password hashing and opaque bearer tokens.

Passwords are hashed with Argon2. Tokens are 256-bit random secrets; because they are not
guessable, a fast SHA-256 hash is the right way to store them (a slow hash adds nothing).
"""

import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.models.enums import TokenKind

_hasher = PasswordHasher()

TOKEN_PREFIX = {
    TokenKind.session: "pbs_",
    TokenKind.personal: "pbp_",
    TokenKind.connector: "pbc_",
}

# Verified against when the username is unknown, so the response time does not reveal it.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False


def new_token(kind: TokenKind) -> str:
    return TOKEN_PREFIX[kind] + secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
