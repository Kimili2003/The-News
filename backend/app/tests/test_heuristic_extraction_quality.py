from types import SimpleNamespace

from app.services.extraction.heuristic_llm_provider import (
    _display_claim,
    _pick_quote,
)


def test_heuristic_prefers_a_complete_sentence_over_a_search_fragment():
    item = SimpleNamespace(
        title="Artificial intelligence",
        raw_text=None,
        snippet=(
            "machines. Active organizations in the open-source AI community "
            "include Hugging Face, Google, EleutherAI, and Meta. Various models"
        ),
    )

    assert _pick_quote(item) == (
        "Active organizations in the open-source AI community include "
        "Hugging Face, Google, EleutherAI, and Meta."
    )


def test_heuristic_uses_the_title_when_no_sentence_is_reviewable():
    item = SimpleNamespace(
        title="AI Supply Chain Provenance Explorer",
        raw_text=None,
        snippet="AI Supply Chain Provenance Explorer&nbsp;&nbsp;Publisher",
    )

    assert _pick_quote(item) == "AI Supply Chain Provenance Explorer"


def test_heuristic_decodes_entities_only_in_display_text():
    evidence_span = "C2PA is an open standard&nbsp;for content provenance."

    assert _display_claim(evidence_span) == (
        "C2PA is an open standard for content provenance."
    )
    assert "&nbsp;" in evidence_span


def test_heuristic_removes_remote_html_from_display_text():
    span = (
        "Hi HN,<p>I built a provenance tool.</p>"
        "It verifies signed records for AI agents."
    )

    assert _display_claim(span) == (
        "Hi HN, I built a provenance tool. It verifies signed records for AI agents."
    )
