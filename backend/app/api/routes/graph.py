from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.errors import api_error
from app.api.schemas import (
    GraphBuildRequest,
    GraphBuildRunListResponse,
    GraphBuildRunResponse,
    GraphNeighborhoodResponse,
    GraphRetrieveRequest,
    GraphRetrieveResponse,
    GraphTraceResponse,
)
from app.api.serializers import graph_build_run_item
from app.models import GraphBuildRun, GraphNodeType, GraphRetrievalQueryType, GraphRetrievalTrace
from app.services.graph.graph_builder import build_graph
from app.services.graph.graph_retrieval import graph_neighborhood, retrieve
from app.services.graph.graph_traversal import trace_payload

router = APIRouter(prefix="/graph", tags=["graph"])
admin_router = APIRouter(prefix="/admin/graph", tags=["admin-graph"])


@admin_router.post("/build", response_model=GraphBuildRunResponse)
def run_graph_build(payload: GraphBuildRequest | None = None, db: Session = Depends(get_db)) -> dict:
    _ = payload
    run = build_graph(db)
    return {"graphBuildRun": graph_build_run_item(run)}


@admin_router.get("/build-runs", response_model=GraphBuildRunListResponse)
def list_graph_build_runs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> dict:
    query = db.query(GraphBuildRun)
    total = query.count()
    runs = query.order_by(GraphBuildRun.created_at.desc()).offset(offset).limit(limit).all()
    return {"items": [graph_build_run_item(run) for run in runs], "limit": limit, "offset": offset, "total": total}


@admin_router.get("/build-runs/{run_id}", response_model=GraphBuildRunResponse)
def get_graph_build_run(run_id: UUID, db: Session = Depends(get_db)) -> dict:
    run = db.get(GraphBuildRun, run_id)
    if run is None:
        raise api_error(404, "GRAPH_BUILD_RUN_NOT_FOUND", "Graph build run was not found.", {"graphBuildRunId": str(run_id)})
    return {"graphBuildRun": graph_build_run_item(run)}


@router.get("/events/{event_id}", response_model=GraphNeighborhoodResponse)
def get_graph_event(event_id: UUID, db: Session = Depends(get_db)) -> dict:
    return graph_neighborhood(db, GraphNodeType.event, event_id, depth=1)


@router.get("/claims/{claim_id}", response_model=GraphNeighborhoodResponse)
def get_graph_claim(claim_id: UUID, db: Session = Depends(get_db)) -> dict:
    return graph_neighborhood(db, GraphNodeType.claim, claim_id, depth=1)


@router.get("/entities/{entity_id}", response_model=GraphNeighborhoodResponse)
def get_graph_entity(entity_id: UUID, db: Session = Depends(get_db)) -> dict:
    return graph_neighborhood(db, GraphNodeType.entity, entity_id, depth=1)


@router.get("/sources/{source_id}", response_model=GraphNeighborhoodResponse)
def get_graph_source(source_id: UUID, db: Session = Depends(get_db)) -> dict:
    return graph_neighborhood(db, GraphNodeType.source, source_id, depth=1)


@router.get("/events/{event_id}/neighborhood", response_model=GraphNeighborhoodResponse)
def get_graph_event_neighborhood(event_id: UUID, depth: int = Query(default=1, ge=1, le=3), db: Session = Depends(get_db)) -> dict:
    return graph_neighborhood(db, GraphNodeType.event, event_id, depth=depth)


@router.get("/claims/{claim_id}/evidence-paths", response_model=GraphRetrieveResponse)
def get_claim_evidence_paths(claim_id: UUID, db: Session = Depends(get_db)) -> dict:
    return retrieve(db, GraphRetrievalQueryType.claim_support_check, {"claimId": str(claim_id)})


@router.get("/entities/{entity_id}/event-history", response_model=GraphRetrieveResponse)
def get_entity_event_history(entity_id: UUID, db: Session = Depends(get_db)) -> dict:
    return retrieve(db, GraphRetrievalQueryType.entity_event_history, {"entityId": str(entity_id)})


@router.post("/retrieve", response_model=GraphRetrieveResponse)
def retrieve_graph(payload: GraphRetrieveRequest, db: Session = Depends(get_db)) -> dict:
    return retrieve(db, payload.queryType, payload.queryPayload)


@router.get("/retrieval-traces/{trace_id}", response_model=GraphTraceResponse)
def get_retrieval_trace(trace_id: UUID, db: Session = Depends(get_db)) -> dict:
    trace = db.get(GraphRetrievalTrace, trace_id)
    if trace is None:
        raise api_error(404, "GRAPH_RETRIEVAL_TRACE_NOT_FOUND", "Graph retrieval trace was not found.", {"traceId": str(trace_id)})
    return {"trace": trace_payload(trace)}
