"""ai suggestions and connector tokens

Revision ID: d46af435c57e
Revises: 6b75b02277a7
Create Date: 2026-12-26 23:01:33.092757

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d46af435c57e"
down_revision: str | Sequence[str] | None = "6b75b02277a7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TOKEN_KIND = op.f("ck_auth_tokens_token_kind")
ACTIVE_OR_PENDING = op.f("ck_targets_active_or_pending")


def upgrade() -> None:
    """Upgrade schema."""
    for name in ("is_pending", "is_swap"):
        op.add_column(
            "targets",
            sa.Column(name, sa.Boolean(), server_default=sa.text("false"), nullable=False),
        )
    op.create_index(
        "uq_targets_one_pending_per_item",
        "targets",
        ["template_item_id"],
        unique=True,
        postgresql_where=sa.text("is_pending"),
    )
    op.create_check_constraint(ACTIVE_OR_PENDING, "targets", "NOT (is_active AND is_pending)")
    op.drop_constraint(TOKEN_KIND, "auth_tokens", type_="check")
    op.create_check_constraint(
        TOKEN_KIND, "auth_tokens", "kind IN ('session', 'personal', 'connector')"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DELETE FROM auth_tokens WHERE kind = 'connector'")
    op.drop_constraint(TOKEN_KIND, "auth_tokens", type_="check")
    op.create_check_constraint(TOKEN_KIND, "auth_tokens", "kind IN ('session', 'personal')")
    op.drop_constraint(ACTIVE_OR_PENDING, "targets", type_="check")
    op.drop_index(
        "uq_targets_one_pending_per_item",
        table_name="targets",
        postgresql_where=sa.text("is_pending"),
    )
    op.drop_column("targets", "is_swap")
    op.drop_column("targets", "is_pending")
