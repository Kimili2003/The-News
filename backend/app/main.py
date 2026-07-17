from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import http_exception_handler, unhandled_exception_handler, validation_exception_handler
from app.api.routes import admin_clustering, admin_evaluation, admin_events, admin_extraction, admin_jobs, admin_raw_items, admin_scoring, ask, claims, events, evidence, graph, intelligence, settings, source_intelligence, sources, topic_runs, topic_runs_stream, watchlists

app = FastAPI(title="Evidence Intelligence Backend", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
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
