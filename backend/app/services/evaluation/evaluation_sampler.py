from sqlalchemy.orm import Session

from app.models import (
    AskRun,
    Claim,
    DataOrigin,
    EvaluationSample,
    EvaluationSampleType,
    EvaluationTargetType,
    Evidence,
    EvidenceGap,
    GraphRetrievalTrace,
    SupportType,
)
from app.services.data_origin_guard import NON_REAL_ORIGINS, production_data_guard_enabled


class EvaluationSampler:
    def __init__(self, db: Session, *, data_origin: DataOrigin | None = None, real_only: bool | None = None):
        self.db = db
        self.data_origin = data_origin
        self.real_only = production_data_guard_enabled() if real_only is None else real_only

    def _apply_origin_filter(self, query, model):
        if self.data_origin is not None:
            return query.filter(model.data_origin == self.data_origin)
        if self.real_only:
            return query.filter(~model.data_origin.in_(NON_REAL_ORIGINS))
        return query

    def sample_recent_events(self, limit: int = 10) -> list[EvaluationSample]:
        from app.models import Event

        query = self._apply_origin_filter(self.db.query(Event), Event)
        rows = query.order_by(Event.updated_at.desc()).limit(limit).all()
        return [
            self._sample(EvaluationSampleType.event_clustering, EvaluationTargetType.event, row.id, event_id=row.id, why="recent_event")
            for row in rows
        ]

    def sample_recent_claims(self, limit: int = 10) -> list[EvaluationSample]:
        rows = self._apply_origin_filter(self.db.query(Claim), Claim).order_by(Claim.updated_at.desc()).limit(limit).all()
        return [
            self._sample(
                EvaluationSampleType.claim_extraction,
                EvaluationTargetType.claim,
                row.id,
                event_id=row.event_id,
                claim_id=row.id,
                why="recent_claim",
            )
            for row in rows
        ]

    def sample_recent_evidence(self, limit: int = 10) -> list[EvaluationSample]:
        rows = self._apply_origin_filter(self.db.query(Evidence), Evidence).order_by(Evidence.created_at.desc()).limit(limit).all()
        return [
            self._sample(
                EvaluationSampleType.evidence_linking,
                EvaluationTargetType.evidence,
                row.id,
                source_id=row.source_id,
                event_id=row.claim.event_id if row.claim else None,
                claim_id=row.claim_id,
                evidence_id=row.id,
                why="recent_evidence",
            )
            for row in rows
        ]

    def sample_recent_ask_runs(self, limit: int = 10) -> list[EvaluationSample]:
        rows = self.db.query(AskRun).order_by(AskRun.started_at.desc()).limit(limit).all()
        return [
            self._sample(
                EvaluationSampleType.ask_answer,
                EvaluationTargetType.ask_run,
                row.id,
                ask_run_id=row.id,
                graph_trace_id=row.retrieval_trace_id or row.graph_trace_id,
                why="recent_ask_run",
            )
            for row in rows
        ]

    def sample_recent_graph_traces(self, limit: int = 10) -> list[EvaluationSample]:
        rows = self.db.query(GraphRetrievalTrace).order_by(GraphRetrievalTrace.created_at.desc()).limit(limit).all()
        return [
            self._sample(
                EvaluationSampleType.graph_retrieval,
                EvaluationTargetType.graph_trace,
                row.id,
                graph_trace_id=row.id,
                why="recent_graph_trace",
            )
            for row in rows
        ]

    def sample_low_confidence_high_signal_claims(self, limit: int = 10) -> list[EvaluationSample]:
        rows = self._apply_origin_filter(self.db.query(Claim), Claim).filter(Claim.confidence_score < 45).limit(limit * 3).all()
        rows = [row for row in rows if row.event and float(row.event.signal_score or 0) >= 65][:limit]
        return [
            self._sample(
                EvaluationSampleType.confidence_scoring,
                EvaluationTargetType.claim,
                row.id,
                event_id=row.event_id,
                claim_id=row.id,
                why="low_confidence_high_signal_claim",
            )
            for row in rows
        ]

    def sample_disputed_claims(self, limit: int = 10) -> list[EvaluationSample]:
        rows = self._apply_origin_filter(self.db.query(Claim), Claim).filter(Claim.contradiction_count > 0).limit(limit).all()
        return [
            self._sample(
                EvaluationSampleType.contradiction_detection,
                EvaluationTargetType.claim,
                row.id,
                event_id=row.event_id,
                claim_id=row.id,
                why="disputed_or_contradicted_claim",
            )
            for row in rows
        ]

    def sample_claims_with_open_evidence_gaps(self, limit: int = 10) -> list[EvaluationSample]:
        rows = self.db.query(EvidenceGap).filter(EvidenceGap.status == "open").limit(limit).all()
        if self.data_origin is not None:
            rows = [row for row in rows if row.claim and row.claim.data_origin == self.data_origin]
        elif self.real_only:
            rows = [row for row in rows if row.claim and row.claim.data_origin not in NON_REAL_ORIGINS]
        rows = rows[:limit]
        return [
            self._sample(
                EvaluationSampleType.confidence_scoring,
                EvaluationTargetType.claim,
                row.claim_id,
                event_id=row.claim.event_id if row.claim else None,
                claim_id=row.claim_id,
                why="open_evidence_gap",
                metadata={"evidenceGapId": str(row.id), "gapType": row.gap_type.value},
            )
            for row in rows
        ]

    def sample_community_signal_claims(self, limit: int = 10) -> list[EvaluationSample]:
        rows = self._apply_origin_filter(self.db.query(Claim), Claim).filter(Claim.claim_type == "community_signal").limit(limit).all()
        return [
            self._sample(
                EvaluationSampleType.source_policy,
                EvaluationTargetType.claim,
                row.id,
                event_id=row.event_id,
                claim_id=row.id,
                why="community_signal_claim",
            )
            for row in rows
        ]

    def sample_mentions_evidence(self, limit: int = 10) -> list[EvaluationSample]:
        rows = (
            self._apply_origin_filter(self.db.query(Evidence), Evidence)
            .filter(Evidence.support_type == SupportType.mentions)
            .limit(limit)
            .all()
        )
        return [
            self._sample(
                EvaluationSampleType.evidence_linking,
                EvaluationTargetType.evidence,
                row.id,
                claim_id=row.claim_id,
                evidence_id=row.id,
                source_id=row.source_id,
                why="mentions_evidence",
            )
            for row in rows
        ]

    def sample_secondary_report_evidence(self, limit: int = 10) -> list[EvaluationSample]:
        rows = (
            self._apply_origin_filter(self.db.query(Evidence), Evidence)
            .filter(Evidence.support_type == SupportType.secondary_report)
            .limit(limit)
            .all()
        )
        return [
            self._sample(
                EvaluationSampleType.evidence_linking,
                EvaluationTargetType.evidence,
                row.id,
                claim_id=row.claim_id,
                evidence_id=row.id,
                source_id=row.source_id,
                why="secondary_report_evidence",
            )
            for row in rows
        ]

    def generate(self, sample_types: list[EvaluationSampleType] | None = None, limit: int = 20) -> tuple[list[EvaluationSample], str]:
        selected = sample_types or [
            EvaluationSampleType.evidence_linking,
            EvaluationSampleType.ask_answer,
            EvaluationSampleType.graph_retrieval,
            EvaluationSampleType.confidence_scoring,
            EvaluationSampleType.source_policy,
            EvaluationSampleType.citation_correctness,
        ]
        samples: list[EvaluationSample] = []
        per_kind = max(1, limit // max(len(selected), 1))
        for sample_type in selected:
            if sample_type == EvaluationSampleType.ask_answer:
                samples.extend(self.sample_recent_ask_runs(per_kind))
            elif sample_type == EvaluationSampleType.graph_retrieval:
                samples.extend(self.sample_recent_graph_traces(per_kind))
            elif sample_type == EvaluationSampleType.confidence_scoring:
                samples.extend(self.sample_low_confidence_high_signal_claims(per_kind))
                samples.extend(self.sample_claims_with_open_evidence_gaps(per_kind))
            elif sample_type == EvaluationSampleType.source_policy:
                samples.extend(self.sample_community_signal_claims(per_kind))
            elif sample_type == EvaluationSampleType.citation_correctness:
                samples.extend(self.sample_recent_ask_runs(per_kind))
            elif sample_type == EvaluationSampleType.event_clustering:
                samples.extend(self.sample_recent_events(per_kind))
            elif sample_type == EvaluationSampleType.claim_extraction:
                samples.extend(self.sample_recent_claims(per_kind))
            else:
                samples.extend(self.sample_recent_evidence(per_kind))
            if len(samples) >= limit:
                break
        self.db.flush()
        explanation = (
            "No real records matched the requested sample types."
            if not samples
            else f"Created {min(len(samples), limit)} samples from real persisted records."
        )
        return samples[:limit], explanation

    def _sample(
        self,
        sample_type,
        target_type,
        target_id,
        *,
        why: str,
        source_id=None,
        event_id=None,
        claim_id=None,
        evidence_id=None,
        ask_run_id=None,
        graph_trace_id=None,
        metadata=None,
    ) -> EvaluationSample:
        sample = EvaluationSample(
            sample_type=sample_type,
            target_type=target_type,
            target_id=target_id,
            source_id=source_id,
            event_id=event_id,
            claim_id=claim_id,
            evidence_id=evidence_id,
            ask_run_id=ask_run_id,
            graph_trace_id=graph_trace_id,
            sample_metadata={"whySelected": why, **(metadata or {})},
        )
        self.db.add(sample)
        return sample
