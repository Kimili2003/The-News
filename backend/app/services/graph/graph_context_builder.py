from sqlalchemy.orm import Session

from app.models import GraphEdgeType, GraphNodeType, GraphRetrievalQueryType
from app.services.graph.graph_retrieval import retrieve


def build_context(db: Session, query_type: str | GraphRetrievalQueryType, payload: dict) -> dict:
    try:
        typed_query = query_type if isinstance(query_type, GraphRetrievalQueryType) else GraphRetrievalQueryType(str(query_type))
    except ValueError:
        return {
            "queryType": str(query_type),
            "queryPayload": payload,
            "directAnswerContextCandidates": [],
            "supportingEvidencePaths": [],
            "contradictingPaths": [],
            "mentionsOnlyPaths": [],
            "evidenceGaps": [],
            "sourceIndependenceNotes": [],
            "sourcePolicyLimitations": [],
            "confidenceSignalStatus": {"answerGenerated": False},
            "limitations": ["Unsupported graph retrieval query type for context building."],
            "traceId": None,
        }

    result = retrieve(db, typed_query, payload)
    supporting = [path for path in result["evidencePaths"] if _path_has_edge(path, GraphEdgeType.claim_supported_by_evidence)]
    contradicting = [path for path in result["evidencePaths"] if _path_has_edge(path, GraphEdgeType.claim_contradicted_by_evidence)]
    mentions_only = [path for path in result["evidencePaths"] if _path_has_edge(path, GraphEdgeType.claim_mentioned_by_evidence)]
    gaps = [node for node in result["nodes"] if node["nodeType"] == GraphNodeType.evidence_gap]
    source_notes = [
        edge
        for edge in result["edges"]
        if edge["edgeType"] in {GraphEdgeType.source_independent_of_source, GraphEdgeType.source_derived_from_source}
    ]
    policy_limitations = []
    for node in result["nodes"]:
        if node["nodeType"] == GraphNodeType.source_registry:
            props = node["properties"]
            if not props.get("can_confirm_facts", False):
                policy_limitations.append(f"Source registry {node['refId']} cannot confirm facts.")
            if props.get("requires_corroboration", False):
                policy_limitations.append(f"Source registry {node['refId']} requires corroboration.")

    return {
        "queryType": result["queryType"],
        "queryPayload": result["queryPayload"],
        "directAnswerContextCandidates": result["nodes"],
        "supportingEvidencePaths": supporting,
        "contradictingPaths": contradicting,
        "mentionsOnlyPaths": mentions_only,
        "evidenceGaps": gaps,
        "sourceIndependenceNotes": source_notes,
        "sourcePolicyLimitations": policy_limitations,
        "confidenceSignalStatus": {
            "answerGenerated": False,
            "communitySignalsCannotConfirmFacts": True,
        },
        "limitations": result["limitations"],
        "traceId": result["traceId"],
    }


def _path_has_edge(path: dict, edge_type: GraphEdgeType) -> bool:
    return any(edge["edgeType"] == edge_type for edge in path.get("edges", []))
