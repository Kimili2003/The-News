"""Safe auto-review rule for TopicRun RawItems.

Topic discovery must be useful without the retired admin-review frontend, but
permission to extract a reported claim is not permission to confirm it.
Application-owned ``[DISCOVERY]`` sources may therefore enter extraction with
their restrictive SourceRegistry policy intact. Claim extraction and scoring
still cap news, encyclopedic, and community material at unverified/reported
or signal-only roles.

A RawItem auto-approves only when:
  * it has data_origin=real_ingestion (no seed/fixture leakage)
  * its review_status is still pending (we never override admin decisions)
  * it came from an application-owned discovery connector, or its linked
    SourceRegistry entry satisfies BOTH:
      - can_confirm_facts=True
      - evidence_level in TRUSTED_EVIDENCE_LEVELS

Unregistered and user-managed untrusted sources remain pending.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.time import utc_now
from app.models import (
    DataOrigin,
    EvidenceLevel,
    RawItem,
    RawItemReviewStatus,
    SourceRegistry,
    TopicRun,
    TopicRunRawItem,
)

TRUSTED_EVIDENCE_LEVELS: frozenset[EvidenceLevel] = frozenset(
    {
        EvidenceLevel.primary,
        EvidenceLevel.official_statement,
        EvidenceLevel.primary_record,
        EvidenceLevel.independent_report,
        EvidenceLevel.expert_analysis,
    }
)


def auto_review_topic_raw_items(db: Session, topic_run: TopicRun) -> dict:
    """Auto-approve trusted RawItems bound to this TopicRun.

    Returns a summary dict for audit logging:
        {
            "approved": [str(raw_item_id), ...],
            "skipped_untrusted": [str(raw_item_id), ...],
            "skipped_already_reviewed": [str(raw_item_id), ...],
            "skipped_non_real": [str(raw_item_id), ...],
        }
    """
    approved: list[str] = []
    skipped_untrusted: list[str] = []
    skipped_already_reviewed: list[str] = []
    skipped_non_real: list[str] = []

    # Query bindings directly instead of using the cached relationship.
    # _bind_raw_item adds TopicRunRawItem via db.add() rather than via the
    # relationship API, so topic_run.raw_items may be stale here.
    raw_items = (
        db.query(RawItem)
        .join(TopicRunRawItem, TopicRunRawItem.raw_item_id == RawItem.id)
        .filter(TopicRunRawItem.topic_run_id == topic_run.id)
        .all()
    )

    for raw in raw_items:
        raw_id = str(raw.id)

        if raw.data_origin != DataOrigin.real_ingestion:
            skipped_non_real.append(raw_id)
            continue

        if raw.review_status != RawItemReviewStatus.pending:
            skipped_already_reviewed.append(raw_id)
            continue

        registry = db.query(SourceRegistry).filter(SourceRegistry.source_id == raw.source_id).one_or_none()
        if registry is None:
            skipped_untrusted.append(raw_id)
            continue

        is_application_discovery = bool(raw.source and raw.source.name.startswith("[DISCOVERY]"))
        is_policy_trusted = bool(registry.can_confirm_facts and registry.evidence_level in TRUSTED_EVIDENCE_LEVELS)
        if not is_application_discovery and not is_policy_trusted:
            skipped_untrusted.append(raw_id)
            continue

        raw.review_status = RawItemReviewStatus.reviewed
        raw.reviewed_at = utc_now()
        raw.review_notes = (
            "auto_approved_for_limited_extraction: application discovery policy"
            if is_application_discovery and not is_policy_trusted
            else "auto_approved: trusted SourceRegistry entry"
        )
        approved.append(raw_id)

    db.flush()

    return {
        "approved": approved,
        "skipped_untrusted": skipped_untrusted,
        "skipped_already_reviewed": skipped_already_reviewed,
        "skipped_non_real": skipped_non_real,
    }
