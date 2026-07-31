"""Add missing watchlist item updated timestamp.

Revision ID: 0012_watchlist_item_updated_at
Revises: 0011_real_data_cutover
Create Date: 2026-06-05
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0012_watchlist_item_updated_at"
down_revision: str | None = "0011_real_data_cutover"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Some pre-release databases were created from an older copy of the
    # initial migration that did not include this column. The current initial
    # migration does include it, so this revision must be idempotent for a
    # clean install.
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(
            sa.text("ALTER TABLE watchlist_items ADD COLUMN IF NOT EXISTS updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL")
        )
        return

    columns = {column["name"] for column in sa.inspect(bind).get_columns("watchlist_items")}
    if "updated_at" not in columns:
        with op.batch_alter_table("watchlist_items") as batch_op:
            batch_op.add_column(
                sa.Column(
                    "updated_at",
                    sa.DateTime(timezone=True),
                    server_default=sa.text("CURRENT_TIMESTAMP"),
                    nullable=False,
                )
            )


def downgrade() -> None:
    # `updated_at` belongs to the initial schema in the published migration
    # chain, so downgrading this compatibility revision must not remove it.
    pass
