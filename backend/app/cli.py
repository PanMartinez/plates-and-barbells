"""Admin commands, run by hand: `uv run python -m app.cli <command>`.

Commands:
  set-password EMAIL        Set a user's password (prompted) and sign out every login session.
  set-email CURRENT NEW     Change the email address a user signs in with.
"""

import argparse
import getpass
import sys

from sqlalchemy import select, update

from app.auth.security import hash_password
from app.auth.service import normalize_email
from app.db import get_session_factory
from app.models import AuthToken, User
from app.models.base import utcnow
from app.models.enums import TokenKind


def set_email(current: str, new: str) -> int:
    try:
        email = normalize_email(new)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    with get_session_factory()() as db:
        # Not normalize_email: a user from before email logins may still have a plain name.
        user = db.scalar(select(User).where(User.email == current.strip().lower()))
        if user is None:
            print(f"No user with the email {current!r}.", file=sys.stderr)
            return 1
        if db.scalar(select(User).where(User.email == email, User.id != user.id)):
            print(f"Another user already has the email {email!r}.", file=sys.stderr)
            return 1
        user.email = email
        db.commit()
    print(f"Sign in as {email} from now on. The password is unchanged.")
    return 0


def set_password(email: str) -> int:
    password = getpass.getpass("New password: ")
    if len(password) < 10:
        print("Use at least 10 characters.", file=sys.stderr)
        return 1
    if getpass.getpass("Repeat it: ") != password:
        print("The two entries differ.", file=sys.stderr)
        return 1
    with get_session_factory()() as db:
        user = db.scalar(select(User).where(User.email == email.strip().lower()))
        if user is None:
            print(f"No user with the email {email!r}.", file=sys.stderr)
            return 1
        user.password_hash = hash_password(password)
        db.execute(
            update(AuthToken)
            .where(
                AuthToken.user_id == user.id,
                AuthToken.kind == TokenKind.session,
                AuthToken.revoked_at.is_(None),
            )
            .values(revoked_at=utcnow())
        )
        db.commit()
    print("Password changed. Login sessions were signed out; access tokens still work.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("set-password", help="set a user's password").add_argument("email")
    change = commands.add_parser("set-email", help="change the email a user signs in with")
    change.add_argument("current")
    change.add_argument("new")
    args = parser.parse_args()
    if args.command == "set-password":
        return set_password(args.email)
    if args.command == "set-email":
        return set_email(args.current, args.new)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
