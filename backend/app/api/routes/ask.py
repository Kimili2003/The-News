from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.errors import api_error
from app.models import AskRun, AskRunEvidence
from app.services.ask.ask_router import answer_question
from app.services.ask.ask_schemas import AskAnswer, AskRequest, AskRunEvidenceResponse, AskRunResponse, AskRunsListResponse
from app.services.ask.ask_trace_logger import ask_run_evidence_item, ask_run_item

router = APIRouter(prefix="/ask", tags=["ask"])
admin_router = APIRouter(prefix="/admin/ask-runs", tags=["admin-ask"])


@router.post("", response_model=AskAnswer)
def ask(payload: AskRequest, db: Session = Depends(get_db)) -> AskAnswer:
    return answer_question(db, payload)


@admin_router.get("", response_model=AskRunsListResponse)
def list_ask_runs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> dict:
    query = db.query(AskRun)
    total = query.count()
    runs = query.order_by(AskRun.started_at.desc()).offset(offset).limit(limit).all()
    return {"items": [ask_run_item(run) for run in runs], "limit": limit, "offset": offset, "total": total}


@admin_router.get("/{run_id}", response_model=AskRunResponse)
def get_ask_run(run_id: UUID, db: Session = Depends(get_db)) -> dict:
    run = db.get(AskRun, run_id)
    if run is None:
        raise api_error(404, "ASK_RUN_NOT_FOUND", "Ask run was not found.", {"askRunId": str(run_id)})
    return {"askRun": ask_run_item(run)}


@admin_router.get("/{run_id}/evidence", response_model=AskRunEvidenceResponse)
def get_ask_run_evidence(run_id: UUID, db: Session = Depends(get_db)) -> dict:
    run = db.get(AskRun, run_id)
    if run is None:
        raise api_error(404, "ASK_RUN_NOT_FOUND", "Ask run was not found.", {"askRunId": str(run_id)})
    items = db.query(AskRunEvidence).filter(AskRunEvidence.ask_run_id == run_id).order_by(AskRunEvidence.created_at.asc()).all()
    return {"items": [ask_run_evidence_item(item) for item in items]}
