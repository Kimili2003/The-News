"""Represent cancelled topic runs with a first-class terminal status.

Revision ID: 0016_topic_run_cancelled
Revises: 0015_watchlist_type_length
Create Date: 2026-07-30
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0016_topic_run_cancelled"
down_revision: str | None = "0015_watchlist_type_length"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_VALUES = (
    "pending",
    "planning",
    "discovering_sources",
    "ingesting",
    "extracting",
    "scoring",
    "clustering",
    "building_graph",
    "generating_report",
    "evaluating",
    "needs_review",
    "completed",
    "failed",
    "cancelled",
    "partial_success",
)


def _status_check(values: tuple[str, ...]) -> str:
    quoted = ", ".join(f"'{value}'" for value in values)
    return f"status IN ({quoted})"


def upgrade() -> None:
    op.drop_constraint(
        op.f("ck_topic_runs_topic_run_status"),
        "topic_runs",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_topic_runs_topic_run_status"),
        "topic_runs",
        _status_check(_VALUES),
    )
    op.execute(sa.text("UPDATE topic_runs SET status = 'cancelled' WHERE status = 'failed' AND error_message = 'TopicRun was cancelled.'"))


def downgrade() -> None:
    op.execute(sa.text("UPDATE topic_runs SET status = 'failed' WHERE status = 'cancelled'"))
    op.drop_constraint(
        op.f("ck_topic_runs_topic_run_status"),
        "topic_runs",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_topic_runs_topic_run_status"),
        "topic_runs",
        _status_check(tuple(value for value in _VALUES if value != "cancelled")),
    )
