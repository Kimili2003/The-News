import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.errors import api_error, http_exception_handler, unhandled_exception_handler, validation_exception_handler
from app.api.routes import (
    admin_clustering,
    admin_evaluation,
    admin_events,
    admin_extraction,
    admin_jobs,
    admin_raw_items,
    admin_scoring,
    ask,
    claims,
    events,
    evidence,
    graph,
    intelligence,
    settings,
    source_intelligence,
    sources,
    topic_runs,
    topic_runs_stream,
    watchlists,
)
from app.core.config import get_settings
from app.db.session import SessionLocal, engine
from app.services.ingestion.discovery_dispatcher import (
    shutdown_discovery_executor,
    startup_discovery_executor,
)
from app.services.topic_intelligence import topic_run_service

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(application: FastAPI):
    if get_db not in application.dependency_overrides:
        db = SessionLocal()
        try:
            settings = get_settings()
            deleted = topic_run_service.cleanup_expired_ephemeral_topic_runs(
                db,
                ttl_hours=settings.ephemeral_run_ttl_hours,
                limit=settings.ephemeral_cleanup_batch_size,
            )
            recovered = topic_run_service.recover_interrupted_topic_runs(db)
            if deleted or recovered:
                logger.info(
                    "TopicRun startup maintenance deleted=%s recovered=%s",
                    deleted,
                    recovered,
                )
        finally:
            db.close()
    startup_discovery_executor()
    topic_runs_stream.startup_background_tasks()
    try:
        yield
    finally:
        topic_runs_stream.shutdown_background_tasks()
        shutdown_discovery_executor()
        engine.dispose()


app = FastAPI(
    title="Evidence Intelligence Backend",
    version="0.1.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_exception_handler(HTTPException, http_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(Exception, unhandled_exception_handler)

app.include_router(events.router, prefix="/api")
app.include_router(claims.router, prefix="/api")
app.include_router(evidence.router, prefix="/api")
app.include_router(sources.router, prefix="/api")
app.include_router(source_intelligence.router, prefix="/api")
app.include_router(ask.router, prefix="/api")
app.include_router(ask.admin_router, prefix="/api")
app.include_router(admin_jobs.router, prefix="/api")
app.include_router(admin_jobs.pipeline_router, prefix="/api")
app.include_router(admin_jobs.ingestion_router, prefix="/api")
app.include_router(admin_raw_items.router, prefix="/api")
app.include_router(admin_extraction.router, prefix="/api")
app.include_router(admin_scoring.router, prefix="/api")
app.include_router(admin_clustering.router, prefix="/api")
app.include_router(admin_events.router, prefix="/api")
app.include_router(graph.admin_router, prefix="/api")
app.include_router(graph.router, prefix="/api")
app.include_router(intelligence.router, prefix="/api")
app.include_router(admin_evaluation.router, prefix="/api")
app.include_router(admin_evaluation.qa_router, prefix="/api")
app.include_router(watchlists.router, prefix="/api")
app.include_router(watchlists.personalized_router, prefix="/api")
app.include_router(topic_runs.router, prefix="/api")
app.include_router(topic_runs_stream.router, prefix="/api")
app.include_router(settings.router, prefix="/api")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/live")
def liveness() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health/ready")
def readiness(db: Session = Depends(get_db)) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        raise api_error(
            503,
            "DATABASE_UNAVAILABLE",
            "The database is not ready.",
        ) from None
    return {"status": "ready", "database": "ok"}
