"""email login: users.username becomes users.email

An existing username that is not an email address is kept, so the user is not lost. Change it with
`python -m app.cli set-email <current> <new>`.

Revision ID: a41c7be0d952
Revises: 13910cd6025c
Create Date: 2026-12-27 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a41c7be0d952"
down_revision: str | Sequence[str] | None = "13910cd6025c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_constraint(op.f("uq_users_username"), "users", type_="unique")
    op.alter_column("users", "username", new_column_name="email")
    op.alter_column(
        "users", "email", existing_type=sa.String(length=64), type_=sa.String(length=254)
    )
    op.execute("UPDATE users SET email = lower(trim(email))")
    op.create_unique_constraint(op.f("uq_users_email"), "users", ["email"])


def downgrade() -> None:
    """Downgrade schema. Fails if an address is longer than the old 64 characters."""
    op.drop_constraint(op.f("uq_users_email"), "users", type_="unique")
    op.alter_column(
        "users", "email", existing_type=sa.String(length=254), type_=sa.String(length=64)
    )
    op.alter_column("users", "email", new_column_name="username")
    op.create_unique_constraint(op.f("uq_users_username"), "users", ["username"])
