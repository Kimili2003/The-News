"""Add source intelligence layer.

Revision ID: 0002_source_intelligence_layer
Revises: 0001_initial_schema
Create Date: 2026-06-04
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002_source_intelligence_layer"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

source_type = sa.Enum(
    "official",
    "government",
    "company",
    "academic",
    "news",
    "forum",
    "social",
    "github",
    "database",
    name="source_type",
    native_enum=False,
    create_constraint=True,
)
claim_status = sa.Enum(
    "confirmed",
    "supported",
    "unverified",
    "disputed",
    "contradicted",
    "false",
    "unclear",
    name="claim_status",
    native_enum=False,
    create_constraint=True,
)
evidence_level = sa.Enum(
    "primary",
    "official_statement",
    "primary_record",
    "independent_report",
    "secondary_report",
    "expert_analysis",
    "community_signal",
    "social_signal",
    "unknown",
    name="evidence_level",
    native_enum=False,
    create_constraint=True,
)
ingestion_method = sa.Enum(
    "rss",
    "api",
    "manual",
    "webhook",
    "scraper_allowed",
    "scraper_restricted",
    "dataset",
    "unknown",
    name="ingestion_method",
    native_enum=False,
    create_constraint=True,
)
tos_risk_level = sa.Enum("low", "medium", "high", "prohibited", "unknown", name="tos_risk_level", native_enum=False, create_constraint=True)
source_relationship_type = sa.Enum(
    "independent",
    "same_owner",
    "syndicated_from",
    "cites",
    "quotes",
    "copies",
    "derived_from",
    "republished_from",
    "unknown",
    name="source_relationship_type",
    native_enum=False,
    create_constraint=True,
)
evidence_gap_type = sa.Enum(
    "missing_official_confirmation",
    "missing_independent_report",
    "missing_primary_source",
    "missing_technical_benchmark",
    "missing_contradiction_check",
    "missing_source_independence",
    "missing_domain_expert_analysis",
    "insufficient_direct_evidence",
    "only_community_signal",
    "only_secondary_reports",
    name="evidence_gap_type",
    native_enum=False,
    create_constraint=True,
)
evidence_gap_severity = sa.Enum(
    "low", "medium", "high", "blocking", name="evidence_gap_severity", native_enum=False, create_constraint=True
)
evidence_gap_status = sa.Enum("open", "resolved", "waived", name="evidence_gap_status", native_enum=False, create_constraint=True)


def upgrade() -> None:
    op.create_table(
        "source_registry",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("source_type", source_type, nullable=False),
        sa.Column("evidence_level", evidence_level, server_default="unknown", nullable=False),
        sa.Column("domain_expertise", sa.JSON(), nullable=True),
        sa.Column("reliability_prior", sa.Numeric(), server_default=sa.text("50"), nullable=False),
        sa.Column("can_confirm_facts", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("can_generate_signals", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("requires_corroboration", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("max_claim_status_allowed", claim_status, server_default="unverified", nullable=False),
        sa.Column("confirmation_scope", sa.Text(), server_default="none", nullable=False),
        sa.Column("ingestion_method", ingestion_method, server_default="unknown", nullable=False),
        sa.Column("tos_risk_level", tos_risk_level, server_default="unknown", nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_source_registry_source_id", "source_registry", ["source_id"], unique=True)
    op.create_index("ix_source_registry_source_type", "source_registry", ["source_type"])
    op.create_index("ix_source_registry_evidence_level", "source_registry", ["evidence_level"])

    op.create_table(
        "source_relationships",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("related_source_id", sa.Uuid(), nullable=False),
        sa.Column("relationship_type", source_relationship_type, server_default="unknown", nullable=False),
        sa.Column("root_source_id", sa.Uuid(), nullable=True),
        sa.Column("confidence_score", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["related_source_id"], ["sources.id"]),
        sa.ForeignKeyConstraint(["root_source_id"], ["sources.id"]),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_source_relationships_source_id", "source_relationships", ["source_id"])
    op.create_index("ix_source_relationships_related_source_id", "source_relationships", ["related_source_id"])
    op.create_index("ix_source_relationships_root_source_id", "source_relationships", ["root_source_id"])
    op.create_index("ix_source_relationships_relationship_type", "source_relationships", ["relationship_type"])

    op.create_table(
        "evidence_independence_groups",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("claim_id", sa.Uuid(), nullable=False),
        sa.Column("root_source_id", sa.Uuid(), nullable=False),
        sa.Column("evidence_ids", sa.JSON(), nullable=False),
        sa.Column("independent_source_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("derived_source_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["claim_id"], ["claims.id"]),
        sa.ForeignKeyConstraint(["root_source_id"], ["sources.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_evidence_independence_groups_claim_id", "evidence_independence_groups", ["claim_id"])
    op.create_index("ix_evidence_independence_groups_root_source_id", "evidence_independence_groups", ["root_source_id"])

    op.create_table(
        "evidence_gaps",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("claim_id", sa.Uuid(), nullable=False),
        sa.Column("gap_type", evidence_gap_type, nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("required_source_type", source_type, nullable=True),
        sa.Column("required_evidence_level", evidence_level, nullable=True),
        sa.Column("severity", evidence_gap_severity, server_default="medium", nullable=False),
        sa.Column("status", evidence_gap_status, server_default="open", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution_notes", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["claim_id"], ["claims.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_evidence_gaps_claim_id", "evidence_gaps", ["claim_id"])
    op.create_index("ix_evidence_gaps_gap_type", "evidence_gaps", ["gap_type"])
    op.create_index("ix_evidence_gaps_status", "evidence_gaps", ["status"])

    op.create_table(
        "source_reliability_ledger",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("domain", sa.Text(), nullable=False),
        sa.Column("historical_accuracy", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("correction_rate", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("primary_source_citation_rate", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("contradiction_rate", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("signal_usefulness", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("sample_size", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("confidence_interval", sa.Numeric(), server_default=sa.text("0"), nullable=False),
        sa.Column("last_evaluated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_source_reliability_ledger_source_id", "source_reliability_ledger", ["source_id"])
    op.create_index("ix_source_reliability_ledger_domain", "source_reliability_ledger", ["domain"])


def downgrade() -> None:
    op.drop_index("ix_source_reliability_ledger_domain", table_name="source_reliability_ledger")
    op.drop_index("ix_source_reliability_ledger_source_id", table_name="source_reliability_ledger")
    op.drop_table("source_reliability_ledger")
    op.drop_index("ix_evidence_gaps_status", table_name="evidence_gaps")
    op.drop_index("ix_evidence_gaps_gap_type", table_name="evidence_gaps")
    op.drop_index("ix_evidence_gaps_claim_id", table_name="evidence_gaps")
    op.drop_table("evidence_gaps")
    op.drop_index("ix_evidence_independence_groups_root_source_id", table_name="evidence_independence_groups")
    op.drop_index("ix_evidence_independence_groups_claim_id", table_name="evidence_independence_groups")
    op.drop_table("evidence_independence_groups")
    op.drop_index("ix_source_relationships_relationship_type", table_name="source_relationships")
    op.drop_index("ix_source_relationships_root_source_id", table_name="source_relationships")
    op.drop_index("ix_source_relationships_related_source_id", table_name="source_relationships")
    op.drop_index("ix_source_relationships_source_id", table_name="source_relationships")
    op.drop_table("source_relationships")
    op.drop_index("ix_source_registry_evidence_level", table_name="source_registry")
    op.drop_index("ix_source_registry_source_type", table_name="source_registry")
    op.drop_index("ix_source_registry_source_id", table_name="source_registry")
    op.drop_table("source_registry")
