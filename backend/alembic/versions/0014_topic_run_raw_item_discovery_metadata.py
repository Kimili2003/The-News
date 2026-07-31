"""Store discovery observations on topic-run RawItem bindings.

Revision ID: 0014_discovery_binding_metadata
Revises: 0013_topic_intelligence
Create Date: 2026-07-30
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0014_discovery_binding_metadata"
down_revision: str | None = "0013_topic_intelligence"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "topic_run_raw_items",
        sa.Column("discovery_metadata", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("topic_run_raw_items", "discovery_metadata")
