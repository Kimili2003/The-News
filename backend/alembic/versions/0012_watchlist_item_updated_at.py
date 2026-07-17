"""Add missing watchlist item updated timestamp.

Revision ID: 0012_watchlist_item_updated_at
Revises: 0011_real_data_cutover
Create Date: 2026-06-05
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0012_watchlist_item_updated_at"
down_revision: str | None = "0011_real_data_cutover"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("watchlist_items") as batch_op:
        batch_op.add_column(sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False))


def downgrade() -> None:
    with op.batch_alter_table("watchlist_items") as batch_op:
        batch_op.drop_column("updated_at")
