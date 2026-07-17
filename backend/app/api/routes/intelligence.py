from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.schemas import IntelligenceGraphResponse
from app.services.intelligence_graph_service import build_goal_graph

router = APIRouter(prefix="/intelligence", tags=["intelligence"])


@router.get("/graph", response_model=IntelligenceGraphResponse)
def goal_graph(
    goal: str = Query(min_length=1, max_length=240),
    limit: int = Query(default=20, ge=1, le=40),
    db: Session = Depends(get_db),
) -> dict:
    return build_goal_graph(db, goal=goal, limit=limit)
