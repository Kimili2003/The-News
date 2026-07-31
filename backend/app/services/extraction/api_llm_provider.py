"""LLM provider implementations that call real Anthropic / OpenAI APIs.

These providers ask the model to return strict JSON that matches our
extraction schemas. Each request is wrapped in source-grounding rules so the
model cannot fabricate evidence spans — the validator downstream still
enforces that every span is a literal substring of the RawItem text.

Both providers degrade gracefully:
  * if the SDK is not installed, ``available()`` returns False;
  * if a call fails, we surface the error to the caller (which is wrapped
    by the topic pipeline and recorded in the audit log).

Cheap, fast models are preferred by default (haiku / mini).
"""

from __future__ import annotations

import json
import logging
from typing import Any

from app.models import RawItem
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

logger = logging.getLogger(__name__)


def _raw_text(raw_item: RawItem) -> str:
    return "\n".join(filter(None, [raw_item.title, raw_item.snippet, raw_item.raw_text])).strip()


_EXTRACTION_INSTRUCTIONS = (
    "You extract structured evidence from a single source RawItem. "
    "Strict rules: every evidenceSpan you emit MUST be a verbatim substring of "
    "the supplied raw text — copy directly, do not paraphrase. "
    "Do not invent entities, claims, or sources. "
    "If the text contains no factual claim, return an empty list. "
    "Respond with ONLY valid JSON that matches the requested schema."
)


def _entity_prompt(raw_item: RawItem, source_context: SourceContext) -> str:
    return (
        "Task: extract named entities (companies, models, papers, policies, products).\n"
        f"Source type: {source_context.sourceType}.\n"
        f"Can confirm facts: {source_context.canConfirmFacts}.\n\n"
        f"RAW TEXT:\n{_raw_text(raw_item)[:3500]}\n\n"
        "Return JSON: "
        '{"entities": [{"name": str, "entityType": one of '
        '["person","company","country","government","university","lab","technology",'
        '"product","paper","policy","organization","model","dataset","repo"], '
        '"aliases": [str], "evidenceSpan": str (verbatim substring), '
        '"confidence": float in [0,1], "role": optional str}]}\n'
        "Limit to the 5 most central entities."
    )


def _claim_prompt(raw_item: RawItem, source_context: SourceContext, entities: EntityExtractionResult) -> str:
    entity_names = ", ".join(e.name for e in entities.entities[:5]) or "(none)"
    return (
        "Task: extract atomic, verifiable claims.\n"
        f"Source type: {source_context.sourceType}.\n"
        f"Can confirm facts: {source_context.canConfirmFacts}.\n"
        f"Known entities: {entity_names}.\n\n"
        f"RAW TEXT:\n{_raw_text(raw_item)[:3500]}\n\n"
        "Return JSON: "
        '{"claims": [{"text": str, "claimType": one of '
        '["verified_fact","reported_claim","community_signal","opinion","inference","prediction","disputed_claim"], '
        '"status": "unverified", "evidenceSpan": str (verbatim substring), '
        '"entities": [str], "assumptions": [str], "sourceGrounded": true, '
        '"confidence": float in [0,1], "uncertainty": str, "domain": str, '
        '"subject": optional str, "entityNames": [str]}]}\n'
        "Rules: if Can confirm facts is false, never use claimType 'verified_fact'. "
        "Community/forum sources should use 'community_signal'. "
        "Limit to the 3 most important claims."
    )


def _evidence_classification_prompt(claim_text: str, span: str, source_context: SourceContext) -> str:
    return (
        "Task: classify how an evidence span relates to a claim.\n"
        f"Source: {source_context.sourceType}, can_confirm_facts={source_context.canConfirmFacts}.\n"
        f'CLAIM: "{claim_text}"\n'
        f'EVIDENCE SPAN: "{span}"\n\n'
        "Return JSON: "
        '{"items": [{"claimText": str, "evidenceSpan": str, "supportType": one of '
        '["supports","contradicts","mentions","context","primary_evidence","secondary_report"], '
        '"directness": one of ["direct","indirect","weak","none"], '
        '"explanation": str, "confidence": float in [0,1]}]}\n'
        "Rules: use 'primary_evidence' only if source can confirm facts AND span directly states the claim. "
        "Otherwise prefer 'secondary_report', 'supports', or 'mentions'."
    )


# ── Anthropic ─────────────────────────────────────────────────────────────────


class AnthropicLLMProvider:
    """LLMProvider backed by Claude.

    Usage::

        from anthropic import Anthropic
        set_default_provider(AnthropicLLMProvider(api_key=os.environ["ANTHROPIC_API_KEY"]))
    """

    provider_name = "anthropic"
    model_name = "claude-haiku-4-5"

    def __init__(
        self,
        api_key: str,
        model: str | None = None,
        *,
        timeout_seconds: float = 45,
        max_retries: int = 1,
    ) -> None:
        from anthropic import Anthropic  # imported lazily

        self._client = Anthropic(
            api_key=api_key,
            timeout=timeout_seconds,
            max_retries=max_retries,
        )
        if model:
            self.model_name = model

    @staticmethod
    def available() -> bool:
        try:
            import anthropic  # noqa: F401

            return True
        except ImportError:
            return False

    def _call(self, prompt: str, *, max_tokens: int = 1500) -> dict[str, Any]:
        message = self._client.messages.create(
            model=self.model_name,
            max_tokens=max_tokens,
            system=_EXTRACTION_INSTRUCTIONS,
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(block.text for block in message.content if getattr(block, "type", "") == "text")
        return _parse_json(text)

    def extract_entities(self, raw_item, source_context):
        data = self._call(_entity_prompt(raw_item, source_context))
        return _coerce_entities(data)

    def extract_claims(self, raw_item, source_context, extracted_entities):
        data = self._call(_claim_prompt(raw_item, source_context, extracted_entities))
        return _coerce_claims(data)

    def extract_evidence_spans(self, raw_item, claims):
        # Reuse the evidenceSpan from each claim — already validated to be a
        # substring downstream.
        spans = [EvidenceSpanCandidate(claimText=c.text, evidenceSpan=c.evidenceSpan or c.text) for c in claims.claims if c.evidenceSpan]
        return EvidenceSpanExtractionResult(spans=spans)

    def classify_evidence_support(self, claim, evidence_span, source_context):
        prompt = _evidence_classification_prompt(getattr(claim, "text", str(claim)), evidence_span or "", source_context)
        data = self._call(prompt, max_tokens=600)
        return _coerce_evidence_classification(data, claim_text=getattr(claim, "text", str(claim)), span=evidence_span or "")

    def detect_contradictions(self, claims, evidence_items, event_context=None):
        # Skip — the heuristic / production pipeline can call this lazily.
        return ContradictionDetectionResult(contradictions=[])


# ── OpenAI ────────────────────────────────────────────────────────────────────


class OpenAILLMProvider:
    """LLMProvider backed by OpenAI."""

    provider_name = "openai"
    model_name = "gpt-4o-mini"

    def __init__(
        self,
        api_key: str,
        model: str | None = None,
        *,
        timeout_seconds: float = 45,
        max_retries: int = 1,
    ) -> None:
        from openai import OpenAI

        self._client = OpenAI(
            api_key=api_key,
            timeout=timeout_seconds,
            max_retries=max_retries,
        )
        if model:
            self.model_name = model

    @staticmethod
    def available() -> bool:
        try:
            import openai  # noqa: F401

            return True
        except ImportError:
            return False

    def _call(self, prompt: str, *, max_tokens: int = 1500) -> dict[str, Any]:
        response = self._client.chat.completions.create(
            model=self.model_name,
            response_format={"type": "json_object"},
            max_tokens=max_tokens,
            messages=[
                {"role": "system", "content": _EXTRACTION_INSTRUCTIONS},
                {"role": "user", "content": prompt},
            ],
        )
        text = response.choices[0].message.content or "{}"
        return _parse_json(text)

    def extract_entities(self, raw_item, source_context):
        data = self._call(_entity_prompt(raw_item, source_context))
        return _coerce_entities(data)

    def extract_claims(self, raw_item, source_context, extracted_entities):
        data = self._call(_claim_prompt(raw_item, source_context, extracted_entities))
        return _coerce_claims(data)

    def extract_evidence_spans(self, raw_item, claims):
        spans = [EvidenceSpanCandidate(claimText=c.text, evidenceSpan=c.evidenceSpan or c.text) for c in claims.claims if c.evidenceSpan]
        return EvidenceSpanExtractionResult(spans=spans)

    def classify_evidence_support(self, claim, evidence_span, source_context):
        prompt = _evidence_classification_prompt(getattr(claim, "text", str(claim)), evidence_span or "", source_context)
        data = self._call(prompt, max_tokens=600)
        return _coerce_evidence_classification(data, claim_text=getattr(claim, "text", str(claim)), span=evidence_span or "")

    def detect_contradictions(self, claims, evidence_items, event_context=None):
        return ContradictionDetectionResult(contradictions=[])


# ── shared helpers ────────────────────────────────────────────────────────────


def _parse_json(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        # Strip optional ```json fence
        text = text.strip("`").strip()
        if text.lower().startswith("json"):
            text = text[4:].strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        logger.warning("LLM returned non-JSON output: %s", text[:200])
        raise ValueError(f"LLM did not return JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ValueError("LLM JSON root must be an object")
    return parsed


def _coerce_entities(data: dict[str, Any]) -> EntityExtractionResult:
    items = data.get("entities") or []
    out: list[EntityCandidate] = []
    for it in items[:10]:
        try:
            out.append(EntityCandidate(**it))
        except Exception as exc:  # noqa: BLE001
            logger.debug("entity candidate rejected: %s", exc)
    return EntityExtractionResult(entities=out)


def _coerce_claims(data: dict[str, Any]) -> ClaimExtractionResult:
    items = data.get("claims") or []
    out: list[ClaimCandidate] = []
    for it in items[:5]:
        # Required fields fill-in.
        it.setdefault("status", "unverified")
        it.setdefault("sourceGrounded", True)
        it.setdefault("confidence", 0.5)
        it.setdefault("entities", [])
        it.setdefault("entityNames", it.get("entities") or [])
        try:
            out.append(ClaimCandidate(**it))
        except Exception as exc:  # noqa: BLE001
            logger.debug("claim candidate rejected: %s", exc)
    return ClaimExtractionResult(claims=out)


def _coerce_evidence_classification(data: dict[str, Any], *, claim_text: str, span: str) -> EvidenceClassificationResult:
    items = data.get("items") or []
    out: list[EvidenceClassificationItem] = []
    for it in items[:5]:
        it.setdefault("claimText", claim_text[:240] or "claim")
        it.setdefault("evidenceSpan", span[:480] or "span")
        it.setdefault("directness", "weak")
        it.setdefault("explanation", "LLM classification")
        it.setdefault("confidence", 0.5)
        try:
            out.append(EvidenceClassificationItem(**it))
        except Exception as exc:  # noqa: BLE001
            logger.debug("evidence classification rejected: %s", exc)
    if not out:
        # Conservative fallback: emit a single 'mentions' item so the pipeline
        # still attaches the span.
        out.append(
            EvidenceClassificationItem(
                claimText=claim_text[:240] or "claim",
                evidenceSpan=span[:480] or "span",
                supportType="mentions",
                directness="weak",
                explanation="LLM did not classify; default mentions",
                confidence=0.3,
            )
        )
    return EvidenceClassificationResult(items=out)
