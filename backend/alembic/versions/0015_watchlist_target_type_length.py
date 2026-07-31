"""Align the watchlist target type column with the expanded enum.

Revision ID: 0015_watchlist_type_length
Revises: 0014_discovery_binding_metadata
Create Date: 2026-07-30
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0015_watchlist_type_length"
down_revision: str | None = "0014_discovery_binding_metadata"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("watchlist_items") as batch_op:
        batch_op.alter_column(
            "target_type",
            existing_type=sa.String(length=10),
            type_=sa.String(length=12),
            existing_nullable=False,
        )


def downgrade() -> None:
    bind = op.get_bind()
    longest_value = bind.execute(sa.text("SELECT MAX(LENGTH(target_type)) FROM watchlist_items")).scalar_one_or_none()
    if longest_value is not None and int(longest_value) > 10:
        raise RuntimeError("Cannot shrink watchlist_items.target_type while values longer than 10 characters exist.")
    with op.batch_alter_table("watchlist_items") as batch_op:
        batch_op.alter_column(
            "target_type",
            existing_type=sa.String(length=12),
            type_=sa.String(length=10),
            existing_nullable=False,
        )
