"""Map (SourceType, SourceRegistry policy) to an **evidence role**.

This is the policy reading the user sees on every crawled card. It is derived
purely from `SourceRegistry` fields — `can_confirm_facts`, `can_generate_signals`,
`requires_corroboration`, `evidence_level`, plus `Source.source_type`. No LLM
analysis, no guessing. The point is to show what the system can legitimately
do with this RawItem before any extraction runs.

Roles (frozen vocabulary so the UI can color-code reliably):

* ``primary_confirms``   — Source can confirm facts AND is a primary record
                            (official statement, primary record, expert
                            analysis). E.g. arXiv preprint, government press
                            release, OpenAI blog.
* ``engineering_activity`` — Confirmable activity from code / artefact hosts:
                              GitHub releases, Hugging Face model cards.
* ``reports_event``       — Independent news / secondary report; usable for
                            event discovery and reported claims but needs
                            corroboration before confirmation.
* ``encyclopedic``        — Wikipedia & similar: usable for context and
                            background, weak corroborator.
* ``community_signal``    — Forum / social / GitHub Issues: not a confirmation,
                            only a signal that interest/activity exists.
* ``unknown``             — No registry entry; tag conservatively.

Each role carries a short ``label`` (human-readable), a ``tone`` (color
bucket: green / blue / amber / red / slate), and a ``hint`` (one-line
reminder of what this item can and cannot do).
"""
from __future__ import annotations

from dataclasses import dataclass

from app.models import EvidenceLevel, Source, SourceRegistry, SourceType


@dataclass(frozen=True)
class EvidenceRole:
    code: str
    label: str
    tone: str  # color bucket
    canConfirmFacts: bool
    requiresCorroboration: bool
    hint: str

    def as_dict(self) -> dict:
        return {
            "code": self.code,
            "label": self.label,
            "tone": self.tone,
            "canConfirmFacts": self.canConfirmFacts,
            "requiresCorroboration": self.requiresCorroboration,
            "hint": self.hint,
        }


_PRIMARY_LEVELS = {
    EvidenceLevel.primary,
    EvidenceLevel.official_statement,
    EvidenceLevel.primary_record,
    EvidenceLevel.expert_analysis,
}


def derive_role(source: Source, registry: SourceRegistry | None) -> EvidenceRole:
    """Return the evidence role for a (source, registry) pair."""
    if registry is None:
        return EvidenceRole(
            code="unknown",
            label="Unknown source policy",
            tone="slate",
            canConfirmFacts=False,
            requiresCorroboration=True,
            hint=(
                "No SourceRegistry entry exists for this source — treat all "
                "content as unverified context only."
            ),
        )

    can_confirm = bool(registry.can_confirm_facts)
    needs_corroboration = bool(registry.requires_corroboration)
    level = registry.evidence_level
    stype = source.source_type

    # GitHub releases + company official → engineering activity
    if stype == SourceType.github and can_confirm:
        return EvidenceRole(
            code="engineering_activity",
            label="Engineering activity",
            tone="blue",
            canConfirmFacts=True,
            requiresCorroboration=False,
            hint=(
                "Confirms that an artefact (release, repo) exists, but does "
                "not by itself prove claims made by the project's marketing."
            ),
        )

    # Primary statements / records / academic → primary confirms
    if can_confirm and level in _PRIMARY_LEVELS:
        return EvidenceRole(
            code="primary_confirms",
            label="Primary confirms",
            tone="green",
            canConfirmFacts=True,
            requiresCorroboration=False,
            hint=(
                f"Can confirm facts at evidence level "
                f"'{level.value.replace('_', ' ')}' — first-party / authoritative."
            ),
        )

    # News & independent report → reports event
    if stype == SourceType.news or level in {EvidenceLevel.independent_report, EvidenceLevel.secondary_report}:
        return EvidenceRole(
            code="reports_event",
            label="Reports event",
            tone="amber",
            canConfirmFacts=can_confirm,
            requiresCorroboration=True,
            hint=(
                "Useful for event discovery and reported claims; needs "
                "corroboration from a primary source before promotion."
            ),
        )

    # Encyclopedic / academic fallback
    if stype == SourceType.academic and level == EvidenceLevel.expert_analysis:
        return EvidenceRole(
            code="encyclopedic",
            label="Encyclopedic context",
            tone="violet",
            canConfirmFacts=True,
            requiresCorroboration=True,
            hint=(
                "Background and context. Suitable for orientation but not "
                "for confirming a contested specific claim on its own."
            ),
        )

    # Forum / social / community signal level
    if (
        stype in {SourceType.forum, SourceType.social}
        or level in {EvidenceLevel.community_signal, EvidenceLevel.social_signal}
    ):
        return EvidenceRole(
            code="community_signal",
            label="Community signal",
            tone="red",
            canConfirmFacts=False,
            requiresCorroboration=True,
            hint=(
                "Signal-only: indicates interest, activity or discussion — "
                "not a confirmation of any underlying claim."
            ),
        )

    # Default conservative fallback
    return EvidenceRole(
        code="unverified_context",
        label="Unverified context",
        tone="slate",
        canConfirmFacts=False,
        requiresCorroboration=True,
        hint="No matching policy — treat as context only.",
    )
