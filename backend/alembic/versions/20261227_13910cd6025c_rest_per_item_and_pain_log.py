"""rest per item and pain log

Revision ID: 13910cd6025c
Revises: d46af435c57e
Create Date: 2026-12-27 14:31:56.101107

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "13910cd6025c"
down_revision: str | Sequence[str] | None = "d46af435c57e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REST_RANGE = op.f("ck_template_items_rest_seconds_range")


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "pain_entries",
        sa.Column(
            "kind",
            sa.Enum(
                "pain",
                "contusion",
                "strain",
                "other",
                name="pain_kind",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("body_area", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.SmallInteger(), nullable=False),
        sa.Column("started_on", sa.Date(), nullable=False),
        sa.Column("healed_on", sa.Date(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "healed_on IS NULL OR healed_on >= started_on",
            name=op.f("ck_pain_entries_healed_after_start"),
        ),
        sa.CheckConstraint(
            "severity BETWEEN 0 AND 10", name=op.f("ck_pain_entries_severity_range")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_pain_entries_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pain_entries")),
    )
    op.create_index(op.f("ix_pain_entries_user_id"), "pain_entries", ["user_id"], unique=False)
    op.add_column(
        "template_items",
        sa.Column("rest_seconds", sa.SmallInteger(), server_default=sa.text("120"), nullable=False),
    )
    op.create_check_constraint(REST_RANGE, "template_items", "rest_seconds BETWEEN 0 AND 900")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(REST_RANGE, "template_items", type_="check")
    op.drop_column("template_items", "rest_seconds")
    op.drop_index(op.f("ix_pain_entries_user_id"), table_name="pain_entries")
    op.drop_table("pain_entries")
