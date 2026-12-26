"""Admin commands, run by hand: `uv run python -m app.cli <command>`.

Commands:
  set-password USERNAME   Set a user's password (prompted) and sign out every login session.
"""

import argparse
import getpass
import sys

from sqlalchemy import select, update

from app.auth.security import hash_password
from app.db import get_session_factory
from app.models import AuthToken, User
from app.models.base import utcnow
from app.models.enums import TokenKind


def set_password(username: str) -> int:
    password = getpass.getpass("New password: ")
    if len(password) < 10:
        print("Use at least 10 characters.", file=sys.stderr)
        return 1
    if getpass.getpass("Repeat it: ") != password:
        print("The two entries differ.", file=sys.stderr)
        return 1
    with get_session_factory()() as db:
        user = db.scalar(select(User).where(User.username == username))
        if user is None:
            print(f"No user named {username!r}.", file=sys.stderr)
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
    commands.add_parser("set-password", help="set a user's password").add_argument("username")
    args = parser.parse_args()
    if args.command == "set-password":
        return set_password(args.username)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
