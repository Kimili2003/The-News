from app.models import TopicRun


def answer_topic_question(topic_run: TopicRun, question: str) -> dict:
    report = topic_run.report
    if report is None or not report.citations:
        return {
            "topicRunId": topic_run.id,
            "question": question,
            "answer": "Insufficient evidence for a topic-scoped GraphRAG answer.",
            "citations": [],
            "graphPaths": [],
            "limitations": ["No cited Evidence records are available for this TopicRun."],
            "status": "insufficient_evidence",
        }
    graph_paths = _paths(topic_run)
    return {
        "topicRunId": topic_run.id,
        "question": question,
        "answer": report.executive_summary,
        "citations": report.citations,
        "graphPaths": graph_paths,
        "limitations": report.limitations,
        "status": "answered_with_evidence_paths" if graph_paths else "partial_success",
    }


def _paths(topic_run: TopicRun) -> list[dict]:
    graph_view = topic_run.graph_view
    if graph_view is None:
        return []
    edges = graph_view.edges_json or []
    nodes = graph_view.nodes_json or []
    node_ids = {node["id"] for node in nodes}
    evidence_edges = [edge for edge in edges if edge["type"] in {"claim_supported_by_evidence", "claim_contradicted_by_evidence", "claim_mentioned_by_evidence"}]
    return [{"nodes": list(node_ids), "edges": [edge["id"] for edge in evidence_edges], "label": "topic_evidence_graph_path"}] if evidence_edges else []
