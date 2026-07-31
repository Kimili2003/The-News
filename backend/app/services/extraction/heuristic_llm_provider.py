"""Heuristic (non-LLM) extraction provider used as a dev/demo fallback.

This provider produces conservative, source-grounded outputs by quoting the
raw item's title or snippet — it never invents facts. It exists so that the
Step 12A pipeline produces visible claims and evidence in a fresh dev
environment with no Anthropic/OpenAI API key configured.

Production deployments should replace this with a real LLM-backed provider
via ``set_default_provider``.

Boundaries:
  * Every claim ``text`` is an extractive sentence or title from the source,
    normalized only for safe display and never paraphrased or invented.
  * Every claim ``claimType`` derives from SourceContext.canConfirmFacts +
    sourceType, mirroring the SourceRegistry policy.
  * Confidence is capped low (0.35) to reflect that this is a heuristic.
  * Evidence support type is always ``mentions`` — never ``supports``
    or ``primary_evidence`` — so this fallback cannot promote a claim to
    a confirmed fact on its own.
"""

from __future__ import annotations

import re
from html import unescape as html_unescape

from app.models import RawItem
from app.models.enums import ClaimStatus, ClaimType, SupportType
from app.services.extraction.extraction_schemas import (
    ClaimCandidate,
    ClaimExtractionResult,
    ContradictionDetectionResult,
    EntityCandidate,
    EntityExtractionResult,
    EvidenceClassificationItem,
    EvidenceClassificationResult,
    EvidenceSpanCandidate,
    EvidenceSpanExtractionResult,
    SourceContext,
)

# Conservative heuristic claim cap per RawItem.
_MAX_CLAIMS = 1
_HEURISTIC_CONFIDENCE = 0.35
_CLAIM_TEXT_LIMIT = 240


_EVIDENCE_SPAN_LIMIT = 480  # under MAX_EVIDENCE_SPAN_CHARS=500


def _complete_sentence(value: str | None) -> str | None:
    """Return the first reviewable complete sentence as a literal substring."""
    if not value:
        return None
    for candidate in re.split(r"(?<=[.!?])\s+", value):
        span = candidate.strip()
        display = html_unescape(re.sub(r"\s+", " ", span)).strip()
        if not 45 <= len(display) <= _CLAIM_TEXT_LIMIT:
            continue
        if display[-1] not in ".!?":
            continue
        if not (display[0].isupper() or display[0].isdigit()):
            continue
        if len(re.findall(r"[A-Za-z]", display)) < 25:
            continue
        lowered = display.lower()
        if (
            "doi:" in lowered
            or lowered.startswith(("[open,", "[closed,", "generated:", "source:"))
            or re.match(r"^[^.;]{1,24};\s+\S+", display)
        ):
            continue
        return span
    return None


def _pick_quote(raw_item: RawItem) -> str:
    """Pick the most reviewable extractive text from a RawItem.

    Complete sentences are preferred over search-result fragments. The
    returned evidence remains verbatim because the validator requires a
    literal substring of (title || snippet || raw_text).
    """
    for candidate in (raw_item.raw_text, raw_item.snippet):
        sentence = _complete_sentence(candidate)
        if sentence:
            return sentence
    for candidate in (raw_item.title, raw_item.snippet, raw_item.raw_text):
        if candidate and candidate.strip():
            return candidate.strip()
    return raw_item.title or ""


def _slice_substring(text: str, limit: int) -> str:
    """Slice ``text`` to ``limit`` chars while keeping it a substring of itself.

    No whitespace normalization, no ellipsis. The result must remain a literal
    substring of the source text so the evidence span validator accepts it.
    """
    text = text or ""
    if len(text) <= limit:
        return text
    # Try not to cut a word in half; back up to the last whitespace.
    sliced = text[:limit]
    last_ws = sliced.rfind(" ")
    if last_ws > limit // 2:
        sliced = sliced[:last_ws]
    return sliced


def _display_claim(span: str) -> str:
    """Normalize an extractive span for display without changing its meaning."""
    text = html_unescape(html_unescape(span))
    text = re.sub(r"<[^>]*>", " ", text)
    text = re.sub(r"^[#>*\-\s]+", "", text)
    text = re.sub(r"&(?:#x?[0-9A-Fa-f]*)?$", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:_CLAIM_TEXT_LIMIT] or "heuristic claim"


def _claim_type_for(source_context: SourceContext) -> ClaimType:
    if not source_context.canConfirmFacts:
        if source_context.sourceType in {"forum", "social"}:
            return ClaimType.community_signal
        return ClaimType.reported_claim
    # canConfirmFacts=True still does not entitle the *heuristic* path to
    # produce a verified_fact: that requires evidence support classification
    # downstream. Stay conservative.
    return ClaimType.reported_claim


def _entity_type_for(source_type: str) -> str:
    return {
        "company": "company",
        "academic": "paper",
        "official": "organization",
        "government": "government",
        "news": "organization",
        "forum": "organization",
        "social": "organization",
        "github": "repo",
        "database": "dataset",
    }.get(source_type, "organization")


class HeuristicLLMProvider:
    """Quote-only extraction provider — produces no LLM-generated text."""

    provider_name = "heuristic_quote_only"
    model_name = "heuristic-v1"

    def extract_entities(self, raw_item: RawItem, source_context: SourceContext) -> EntityExtractionResult:
        title = raw_item.title or ""
        if not title.strip():
            return EntityExtractionResult(entities=[])
        # Name may be normalized, but evidenceSpan must remain a literal
        # substring of the RawItem text.
        name = re.sub(r"\s+", " ", title).strip()[:80] or "untitled"
        return EntityExtractionResult(
            entities=[
                EntityCandidate(
                    name=name,
                    entityType=_entity_type_for(source_context.sourceType),
                    aliases=[],
                    evidenceSpan=_slice_substring(title, limit=_EVIDENCE_SPAN_LIMIT),
                    confidence=_HEURISTIC_CONFIDENCE,
                    role="subject",
                )
            ]
        )

    def extract_claims(
        self,
        raw_item: RawItem,
        source_context: SourceContext,
        extracted_entities: EntityExtractionResult,
    ) -> ClaimExtractionResult:
        quote = _pick_quote(raw_item)
        if not quote.strip():
            return ClaimExtractionResult(claims=[])
        claim_type = _claim_type_for(source_context)
        span = _slice_substring(quote, limit=_EVIDENCE_SPAN_LIMIT)
        # Claim text may be normalized for display; evidenceSpan remains the
        # exact source substring used for validation and citation.
        text = _display_claim(span)
        return ClaimExtractionResult(
            claims=[
                ClaimCandidate(
                    text=text,
                    claimType=claim_type,
                    status=ClaimStatus.unverified,
                    evidenceSpan=span,
                    entities=[e.name for e in extracted_entities.entities[:3]],
                    assumptions=[],
                    sourceGrounded=True,
                    confidence=_HEURISTIC_CONFIDENCE,
                    uncertainty="heuristic_extraction: text quoted from source, not LLM-paraphrased",
                    domain=source_context.sourceType,
                    subject=None,
                    entityNames=[e.name for e in extracted_entities.entities[:3]],
                )
            ][:_MAX_CLAIMS]
        )

    def extract_evidence_spans(self, raw_item: RawItem, claims: ClaimExtractionResult) -> EvidenceSpanExtractionResult:
        quote = _pick_quote(raw_item)
        if not quote.strip() or not claims.claims:
            return EvidenceSpanExtractionResult(spans=[])
        span = _slice_substring(quote, limit=_EVIDENCE_SPAN_LIMIT)
        return EvidenceSpanExtractionResult(
            spans=[EvidenceSpanCandidate(claimText=claim.text, evidenceSpan=span) for claim in claims.claims]
        )

    def classify_evidence_support(self, claim, evidence_span: str, source_context: SourceContext) -> EvidenceClassificationResult:
        # Always conservative: heuristic cannot promote to supports/primary.
        claim_text = (getattr(claim, "text", str(claim)) or "heuristic")[:240]
        span = (evidence_span or "heuristic")[:_EVIDENCE_SPAN_LIMIT]
        return EvidenceClassificationResult(
            items=[
                EvidenceClassificationItem(
                    claimText=claim_text,
                    evidenceSpan=span,
                    supportType=SupportType.mentions,
                    directness="weak",
                    explanation="heuristic_extraction: quote-only fallback cannot prove support",
                    confidence=_HEURISTIC_CONFIDENCE,
                )
            ]
        )

    def detect_contradictions(
        self,
        claims: ClaimExtractionResult,
        evidence_items: list,
        event_context: dict | None = None,
    ) -> ContradictionDetectionResult:
        # Heuristic provider never claims contradictions.
        return ContradictionDetectionResult(contradictions=[])
