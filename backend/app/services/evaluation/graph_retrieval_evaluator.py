from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.models import (
    EvaluationEvaluatorType,
    EvaluationResult,
    EvaluationSample,
    EvaluationSampleStatus,
    GraphEdge,
    GraphNode,
    GraphNodeType,
    GraphRetrievalTrace,
    QAFindingCategory,
    QAFindingSeverity,
)
from app.services.evaluation.source_policy_evaluator import create_qa_finding


def evaluate_graph_retrieval(db: Session, sample: EvaluationSample) -> list[EvaluationResult]:
    trace = db.get(GraphRetrievalTrace, sample.graph_trace_id or sample.target_id)
    if trace is None:
        return [_result(sample, "graph_trace_completeness", 0, False, "Graph retrieval trace does not exist.")]

    failures: list[str] = []
    nodes = _nodes(db, trace.retrieved_node_ids or [])
    edges = _edges(db, trace.retrieved_edge_ids or [])
    if len(nodes) != len(set(trace.retrieved_node_ids or [])):
        failures.append("Trace references missing graph nodes.")
    if len(edges) != len(set(trace.retrieved_edge_ids or [])):
        failures.append("Trace references missing graph edges.")
    node_ids = {node.id for node in nodes}
    for edge in edges:
        if edge.source_node_id not in node_ids or edge.target_node_id not in node_ids:
            failures.append("Trace edge is not backed by retrieved source/target nodes.")

    evidence_paths = (trace.trace_json or {}).get("evidencePaths") or []
    for path in evidence_paths:
        path_node_types = [node.get("nodeType") for node in path.get("nodes", [])]
        if "claim" in path_node_types and "evidence" in path_node_types and "source" not in path_node_types:
            failures.append("Claim/evidence path is missing source node.")
        for edge in path.get("edges", []):
            if edge.get("edgeType") == "claim_mentioned_by_evidence" and path.get("label") == "support_path":
                failures.append("Mention path is labeled as support.")

    if any(node.node_type == GraphNodeType.source and (node.properties_json or {}).get("rawTextSourceOfTruth") for node in nodes):
        failures.append("Graph path appears to use raw article text as source of truth.")

    passed = not failures
    if not passed:
        create_qa_finding(
            db,
            QAFindingSeverity.critical,
            QAFindingCategory.graph_path_invalid,
            "Invalid graph retrieval path",
            "; ".join(failures),
            affected_object_type="graph_trace",
            affected_object_id=trace.id,
        )
    return [
        _result(
            sample,
            "graph_path_validity",
            1 if passed else 0,
            passed,
            "; ".join(failures) or "Graph trace node and edge IDs point to persisted structured graph records.",
        ),
        _result(sample, "graph_trace_completeness", 1 if passed else 0, passed, "Trace completeness checked."),
        _result(sample, "fake_graph_path_rate", 0 if passed else 1, passed, "Fake graph path rate is binary per trace sample."),
        _result(
            sample,
            "raw_article_only_graph_usage_rate",
            0 if passed else 1,
            passed,
            "Graph trace was checked for raw-article-only source of truth markers.",
        ),
    ]


def _nodes(db: Session, ids: list[str]) -> list[GraphNode]:
    parsed = [UUID(value) for value in ids]
    return db.query(GraphNode).filter(GraphNode.id.in_(parsed)).all() if parsed else []


def _edges(db: Session, ids: list[str]) -> list[GraphEdge]:
    parsed = [UUID(value) for value in ids]
    return db.query(GraphEdge).filter(GraphEdge.id.in_(parsed)).all() if parsed else []


def _result(sample, metric, score, passed, notes):
    return EvaluationResult(
        sample_id=sample.id,
        metric_name=metric,
        score=Decimal(str(score)),
        passed=passed,
        evaluator_type=EvaluationEvaluatorType.automated,
        notes=notes,
    )


def persist_results(db: Session, sample: EvaluationSample, results: list[EvaluationResult]) -> list[EvaluationResult]:
    for result in results:
        db.add(result)
    sample.status = EvaluationSampleStatus.passed if all(result.passed for result in results) else EvaluationSampleStatus.failed
    db.flush()
    return results
