import re

from app.models import TopicRun

_STOP_WORDS = {
    "a",
    "an",
    "and",
    "are",
    "for",
    "how",
    "in",
    "is",
    "of",
    "on",
    "the",
    "to",
    "was",
    "were",
    "what",
    "when",
    "where",
    "which",
    "who",
    "why",
    "with",
}
_EVIDENCE_EDGE_TYPES = {
    "claim_supported_by_evidence",
    "claim_contradicted_by_evidence",
    "claim_mentioned_by_evidence",
}


def answer_topic_question(topic_run: TopicRun, question: str) -> dict:
    """Answer from question-ranked, topic-scoped claims and graph paths.

    This intentionally performs retrieval rather than open-ended generation:
    the returned prose is assembled only from claim text already present in
    the evaluated report, and citations remain attached to those claims.
    """
    report = topic_run.report
    if report is None or not report.citations:
        return _insufficient(topic_run, question)

    candidates = _report_claims(report)
    if not candidates:
        result = _insufficient(
            topic_run,
            question,
            limitation=(
                "This legacy report has no structured claims that can be "
                "ranked against the question. Re-run the analysis before "
                "using GraphRAG."
            ),
        )
        result["retrieval"] = {
            "mode": "legacy_report_unscoped",
            "matchedClaims": 0,
        }
        return result

    broad_question = _is_broad_evidence_question(question)
    ranked = sorted(
        ((_relevance_score(question, candidate["text"]), candidate) for candidate in candidates),
        key=lambda row: row[0],
        reverse=True,
    )
    matched = [candidate for score, candidate in ranked if broad_question or score > 0][:5]
    if not matched:
        result = _insufficient(
            topic_run,
            question,
            limitation=("No topic claim matched the question. Try names or terms that appear in the collection."),
        )
        result["retrieval"] = {
            "mode": "question_ranked_claims",
            "matchedClaims": 0,
        }
        return result

    citations = _citations_for_claims(report, matched)
    if not citations:
        result = _insufficient(
            topic_run,
            question,
            limitation=(
                "Matching topic claims have no claim-scoped citations, so GraphRAG cannot present them as an evidence-backed answer."
            ),
        )
        result["retrieval"] = {
            "mode": "question_ranked_claims",
            "matchedClaims": len(matched),
            "citedClaims": 0,
        }
        return result
    claim_ids = {str(candidate["claimId"]) for candidate in matched if candidate.get("claimId")}
    evidence_ids = {
        str(_citation_value(citation, "evidenceId", "evidence_id"))
        for citation in citations
        if _citation_value(citation, "evidenceId", "evidence_id")
    }
    graph_paths = _paths(
        topic_run,
        claim_ids=claim_ids,
        evidence_ids=evidence_ids,
    )
    answer = " ".join(candidate["text"] for candidate in matched[:3])
    return {
        "topicRunId": topic_run.id,
        "question": question,
        "answer": answer,
        "citations": citations,
        "graphPaths": graph_paths,
        "limitations": report.limitations,
        "status": ("answered_with_evidence_paths" if graph_paths and citations else "partial_success"),
        "retrieval": {
            "mode": "question_ranked_claims",
            "matchedClaims": len(matched),
            "claimIds": sorted(claim_ids),
        },
    }


def _report_claims(report) -> list[dict]:
    candidates: list[dict] = []
    for section in (
        "confirmed_findings",
        "reported_claims",
        "community_signals",
        "disputed_points",
    ):
        for item in getattr(report, section, None) or []:
            text = item.get("text") or item.get("claim")
            if not text:
                continue
            candidates.append(
                {
                    "text": str(text),
                    "claimId": item.get("claimId") or item.get("claim_id"),
                    "citations": item.get("citations") or [],
                    "section": section,
                }
            )
    return candidates


def _tokens(value: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]", value.lower())
    return {token for token in tokens if token not in _STOP_WORDS and (len(token) > 1 or "\u4e00" <= token <= "\u9fff")}


def _relevance_score(question: str, text: str) -> int:
    question_terms = _tokens(question)
    text_terms = _tokens(text)
    if not question_terms:
        return 0
    overlap = question_terms & text_terms
    score = len(overlap) * 10
    normalized_question = " ".join(question.lower().split()).strip("?.! ")
    if len(normalized_question) >= 4 and normalized_question in text.lower():
        score += 40
    return score


def _is_broad_evidence_question(question: str) -> bool:
    normalized = re.sub(r"\W+", " ", question.lower()).strip()
    broad_english = {
        "evidence",
        "what evidence",
        "show evidence",
        "sources",
        "show sources",
        "what are the sources",
    }
    if normalized in broad_english:
        return True
    compact = re.sub(r"\s+", "", question)
    return compact in {"有什么证据？", "有什么证据", "证据是什么？", "证据是什么", "有哪些证据？", "有哪些证据"}


def _citations_for_claims(report, claims: list[dict]) -> list[dict]:
    claim_ids = {str(claim["claimId"]) for claim in claims if claim.get("claimId")}
    citations: list[dict] = [citation for claim in claims for citation in claim.get("citations") or []]
    if not citations and claim_ids:
        citations = [citation for citation in report.citations if str(_citation_value(citation, "claimId", "claim_id")) in claim_ids]
    unique: dict[str, dict] = {}
    for index, citation in enumerate(citations):
        key = _citation_value(citation, "evidenceId", "evidence_id")
        unique[str(key or index)] = citation
    return list(unique.values())[:10]


def _citation_value(citation: dict, *keys: str):
    for key in keys:
        if citation.get(key) is not None:
            return citation[key]
    return None


def _insufficient(
    topic_run: TopicRun,
    question: str,
    *,
    limitation: str = "No cited Evidence records are available for this TopicRun.",
) -> dict:
    return {
        "topicRunId": topic_run.id,
        "question": question,
        "answer": "Insufficient evidence for a topic-scoped GraphRAG answer.",
        "citations": [],
        "graphPaths": [],
        "limitations": [limitation],
        "status": "insufficient_evidence",
    }


def _paths(
    topic_run: TopicRun,
    *,
    claim_ids: set[str] | None = None,
    evidence_ids: set[str] | None = None,
) -> list[dict]:
    graph_view = topic_run.graph_view
    if graph_view is None:
        return []
    edges = graph_view.edges_json or []
    nodes = graph_view.nodes_json or []

    if claim_ids is None and evidence_ids is None:
        evidence_edges = [edge for edge in edges if edge["type"] in _EVIDENCE_EDGE_TYPES]
        node_ids = {node["id"] for node in nodes}
        return (
            [
                {
                    "nodes": list(node_ids),
                    "edges": [edge["id"] for edge in evidence_edges],
                    "label": "topic_evidence_graph_path",
                }
            ]
            if evidence_edges
            else []
        )

    selected_nodes = {
        *(f"claim:{claim_id}" for claim_id in claim_ids or set()),
        *(f"evidence:{evidence_id}" for evidence_id in evidence_ids or set()),
    }
    selected_edges = [edge for edge in edges if edge.get("source") in selected_nodes or edge.get("target") in selected_nodes]
    evidence_edges = [edge for edge in selected_edges if edge.get("type") in _EVIDENCE_EDGE_TYPES]
    if not evidence_edges:
        return []
    connected_nodes = {endpoint for edge in selected_edges for endpoint in (edge.get("source"), edge.get("target")) if endpoint}
    return [
        {
            "nodes": sorted(connected_nodes),
            "edges": [edge["id"] for edge in selected_edges],
            "label": "question_ranked_topic_evidence_path",
        }
    ]
