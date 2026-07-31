"""Unit tests for Step 12A topic intelligence components.

Covers individual services in isolation: query planning, source planning,
evaluation rules, GraphRAG insufficient-evidence behavior. The end-to-end
flow is covered by test_step12a_topic_intelligence.py.
"""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.services.topic_intelligence.query_planner import (
    EMBODIED_INTELLIGENCE_EXPANSIONS,
    build_query_plan,
    detect_language,
    normalize_topic,
)
from app.services.topic_intelligence.topic_evaluation_runner import evaluate_topic_run
from app.services.topic_intelligence.topic_graphrag_orchestrator import answer_topic_question
from app.services.topic_intelligence.topic_schemas import TopicRunCreateRequest

# ── Query planner ─────────────────────────────────────────────────────────────


def test_normalize_topic_collapses_whitespace():
    assert normalize_topic("  具身  智能  ") == "具身 智能"


def test_normalize_topic_strips_outer_whitespace():
    assert normalize_topic("\t具身智能\n") == "具身智能"


def test_detect_language_chinese():
    assert detect_language("具身智能") == "zh"


def test_detect_language_english():
    assert detect_language("embodied AI robots") == "en"


def test_detect_language_mixed_treats_any_han_as_zh():
    assert detect_language("具身智能 embodied AI") == "zh"


def test_build_query_plan_for_jushen_zhineng_uses_robotics_expansion():
    topic_run = SimpleNamespace(id=uuid4(), topic="具身智能")
    plan = build_query_plan(topic_run)
    assert plan.normalized_query == "具身智能"
    assert plan.topic_category == "robotics_ai"
    assert plan.expanded_queries == EMBODIED_INTELLIGENCE_EXPANSIONS
    # Must include both Chinese and English variants
    assert "具身智能" in plan.expanded_queries
    assert "embodied intelligence" in plan.expanded_queries
    assert "robot learning" in plan.expanded_queries


def test_build_query_plan_marks_expansion_as_non_evidence():
    """Query expansions are retrieval hints, not factual claims."""
    topic_run = SimpleNamespace(id=uuid4(), topic="具身智能")
    plan = build_query_plan(topic_run)
    assert plan.plan_metadata["expansionIsEvidence"] is False
    assert "retrieval hints" in plan.plan_metadata["boundary"]


def test_build_query_plan_for_english_robotics_topic_uses_robotics_expansion():
    topic_run = SimpleNamespace(id=uuid4(), topic="embodied robot foundation models")
    plan = build_query_plan(topic_run)
    assert plan.topic_category == "robotics_ai"
    assert plan.expanded_queries[0] == topic_run.topic
    assert plan.expanded_queries[1:] == EMBODIED_INTELLIGENCE_EXPANSIONS


def test_build_query_plan_for_unknown_topic_falls_back_to_general():
    topic_run = SimpleNamespace(id=uuid4(), topic="AI export controls")
    plan = build_query_plan(topic_run)
    assert plan.topic_category == "general_ai_tech_policy"
    # General topics should not borrow the embodied-AI hint list
    assert "humanoid robot AI" not in plan.expanded_queries


def test_build_query_plan_does_not_replace_an_unrelated_robot_query():
    topic_run = SimpleNamespace(id=uuid4(), topic="robot vacuum safety recall")
    plan = build_query_plan(topic_run)
    assert plan.topic_category == "general_ai_tech_policy"
    assert plan.expanded_queries[0] == "robot vacuum safety recall"
    assert "具身智能" not in plan.expanded_queries


def test_topic_run_request_normalizes_and_deduplicates_categories():
    request = TopicRunCreateRequest(
        topic="  external   search  ",
        sourceCategories=["NEWS", "news", " academic "],
    )
    assert request.topic == "external search"
    assert request.sourceCategories == ["news", "academic"]


def test_topic_run_request_rejects_unknown_or_oversized_category_lists():
    with pytest.raises(ValidationError):
        TopicRunCreateRequest(
            topic="external search",
            sourceCategories=["private_network"],
        )
    with pytest.raises(ValidationError):
        TopicRunCreateRequest(
            topic="external search",
            sourceCategories=["news"] * 10,
        )


# ── Evaluation runner ─────────────────────────────────────────────────────────


def _topic_run_with_report(**report_fields):
    defaults = {
        "executive_summary": "",
        "confirmed_findings": [],
        "reported_claims": [],
        "community_signals": [],
        "disputed_points": [],
        "evidence_gaps": [],
        "key_entities": [],
        "timeline_summary": [],
        "graph_summary": {},
        "source_summary": [],
        "confidence_summary": {},
        "signal_summary": {},
        "limitations": [],
        "citations": [],
    }
    defaults.update(report_fields)
    return SimpleNamespace(id=uuid4(), report=SimpleNamespace(**defaults))


def test_evaluation_fails_when_report_missing():
    topic_run = SimpleNamespace(id=uuid4(), report=None)
    result = evaluate_topic_run(topic_run)
    assert result["status"] == "FAIL"
    assert any(f["category"] == "missing_report" for f in result["findings"])


def test_evaluation_fails_when_factual_claims_lack_citations():
    topic_run = _topic_run_with_report(
        reported_claims=[{"text": "Some reported claim"}],
        citations=[],
    )
    result = evaluate_topic_run(topic_run)
    assert result["status"] == "FAIL"
    assert any(f["category"] == "invalid_citation" for f in result["findings"])


def test_evaluation_detects_seed_leakage_in_citations():
    topic_run = _topic_run_with_report(
        citations=[{"evidence_id": "e1", "text": "[DEV SEED] leaked"}],
    )
    result = evaluate_topic_run(topic_run)
    assert result["status"] == "FAIL"
    assert any(f["category"] == "seed_fixture_leakage" for f in result["findings"])


def test_evaluation_fails_when_community_signal_marked_confirmed():
    topic_run = _topic_run_with_report(
        community_signals=[{"text": "x", "status": "confirmed"}],
        citations=[{"evidence_id": "e1"}],
    )
    result = evaluate_topic_run(topic_run)
    assert result["status"] == "FAIL"
    assert any(f["category"] == "community_signal_as_fact" for f in result["findings"])


def test_evaluation_flags_missing_evidence_gaps_as_medium_only():
    """Missing EvidenceGaps is medium severity, not critical, so status can still PASS."""
    topic_run = _topic_run_with_report(
        reported_claims=[{"text": "x"}],
        citations=[{"evidence_id": "e1"}],
        evidence_gaps=[],
    )
    result = evaluate_topic_run(topic_run)
    assert result["status"] == "PASS"
    gap_findings = [f for f in result["findings"] if f["category"] == "evidence_gap_visibility"]
    assert len(gap_findings) == 1
    assert gap_findings[0]["severity"] == "medium"


def test_evaluation_passes_when_report_is_well_formed():
    topic_run = _topic_run_with_report(
        reported_claims=[{"text": "x"}],
        citations=[{"evidence_id": "e1"}],
        evidence_gaps=[{"gap_type": "missing_source_independence"}],
    )
    result = evaluate_topic_run(topic_run)
    assert result["status"] == "PASS"
    assert result["findings"] == []


def test_evaluation_always_lists_all_six_required_checks():
    topic_run = _topic_run_with_report(citations=[{"evidence_id": "e1"}])
    result = evaluate_topic_run(topic_run)
    expected = {
        "citation_correctness",
        "unsupported_claim_check",
        "community_signal_as_fact_check",
        "evidence_gap_visibility_check",
        "graph_path_validity_check",
        "seed_fixture_leakage_check",
    }
    assert expected == set(result["checks"])


# ── GraphRAG orchestrator ─────────────────────────────────────────────────────


def test_graphrag_returns_insufficient_evidence_when_report_is_missing():
    topic_run = SimpleNamespace(id=uuid4(), report=None, graph_view=None)
    result = answer_topic_question(topic_run, "有什么证据？")
    assert result["status"] == "insufficient_evidence"
    assert result["citations"] == []
    assert result["graphPaths"] == []
    assert any("Evidence" in lim for lim in result["limitations"])


def test_graphrag_returns_insufficient_evidence_when_report_has_no_citations():
    report = SimpleNamespace(
        executive_summary="",
        citations=[],
        limitations=[],
    )
    topic_run = SimpleNamespace(id=uuid4(), report=report, graph_view=None)
    result = answer_topic_question(topic_run, "什么进展？")
    assert result["status"] == "insufficient_evidence"


def test_legacy_graphrag_requires_question_rankable_claims_even_with_graph_edges():
    report = SimpleNamespace(
        executive_summary="Embodied AI brief summary.",
        citations=[{"evidence_id": "e1"}],
        limitations=["Limited primary evidence."],
    )
    graph_view = SimpleNamespace(
        nodes_json=[{"id": "n1"}, {"id": "n2"}],
        edges_json=[
            {"id": "edge1", "type": "claim_supported_by_evidence", "source": "n1", "target": "n2"},
        ],
    )
    topic_run = SimpleNamespace(id=uuid4(), report=report, graph_view=graph_view)
    result = answer_topic_question(topic_run, "robot learning?")
    assert result["status"] == "insufficient_evidence"
    assert result["citations"] == []
    assert result["graphPaths"] == []
    assert result["retrieval"]["mode"] == "legacy_report_unscoped"


def test_legacy_graphrag_does_not_return_unscoped_report_citations():
    report = SimpleNamespace(
        executive_summary="Summary",
        citations=[{"evidence_id": "e1"}],
        limitations=[],
    )
    graph_view = SimpleNamespace(
        nodes_json=[{"id": "n1"}],
        edges_json=[
            {"id": "edge1", "type": "event_has_claim", "source": "n1", "target": "n1"},
        ],
    )
    topic_run = SimpleNamespace(id=uuid4(), report=report, graph_view=graph_view)
    result = answer_topic_question(topic_run, "?")
    assert result["status"] == "insufficient_evidence"
    assert result["citations"] == []


def test_graphrag_does_not_fabricate_citations():
    """When no Evidence exists, citations must remain empty, not be invented."""
    topic_run = SimpleNamespace(id=uuid4(), report=None, graph_view=None)
    result = answer_topic_question(topic_run, "make up an answer please")
    assert result["citations"] == []
    assert "Insufficient" in result["answer"]
