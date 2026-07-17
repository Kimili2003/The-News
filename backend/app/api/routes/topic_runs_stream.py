"""Server-Sent Events streaming for live topic-run pipeline progress.

The synchronous ``POST /api/topic-runs/:id/start`` endpoint blocks until the
whole pipeline finishes. For a real-time UI we need to (a) launch the pipeline
in the background and (b) emit each new audit entry as an SSE event.

The frontend opens an ``EventSource`` against ``/api/topic-runs/:id/stream``.
This endpoint:
  * lazily starts the pipeline in a worker thread the first time it is hit
    (if the run is still ``pending``);
  * polls ``TopicRun.topic_metadata.stages`` every 500 ms;
  * emits one ``event: stage`` per new entry;
  * emits ``event: counts`` after each poll with the latest counts;
  * emits ``event: terminal`` once the run reaches a terminal state and ends
    the stream.

This is intentionally simple — no Redis, no broker. It works for a
single-process backend.
"""
from __future__ import annotations

import asyncio
import json
import threading
from collections.abc import AsyncIterator
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.db.session import SessionLocal
from app.models import RawItem, TopicRunRawItem, TopicRunStatus
from app.services.topic_intelligence import topic_run_service

router = APIRouter(prefix="/topic-runs", tags=["topic-runs"])

TERMINAL_STATUSES = {
    TopicRunStatus.completed.value,
    TopicRunStatus.needs_review.value,
    TopicRunStatus.partial_success.value,
    TopicRunStatus.failed.value,
}

# Track which runs we've already kicked off in a worker thread so a refreshed
# EventSource connection does not start the pipeline twice.
_started_runs: set[str] = set()
_started_lock = threading.Lock()


def _kick_off_background(topic_run_id: UUID, phase: str) -> None:
    """Run a topic run phase in a worker thread.

    ``phase`` selects which sub-pipeline to execute:
      * ``crawl`` — planning + source planning + ingestion only
      * ``analyze`` — extraction + scoring + clustering + graph + report + eval
      * ``full`` — both phases back-to-back (legacy ``start_topic_run``)
    """

    def _runner() -> None:
        db = SessionLocal()
        try:
            if phase == "crawl":
                topic_run_service.crawl_topic_run(db, topic_run_id)
            elif phase == "analyze":
                topic_run_service.analyze_topic_run(db, topic_run_id)
            else:
                topic_run_service.start_topic_run(db, topic_run_id)
        except Exception:  # noqa: BLE001
            # Errors are recorded on the TopicRun itself.
            pass
        finally:
            db.close()

    threading.Thread(
        target=_runner, daemon=True, name=f"topic-run-{topic_run_id}-{phase}"
    ).start()


def _ensure_started(db: Session, topic_run_id: UUID, phase: str) -> str:
    """Kick off the requested phase once. Returns the current status."""
    run = topic_run_service.topic_run_or_404(db, topic_run_id)
    # Reset the started-runs registry per phase so we can re-stream the
    # analyze phase after a crawl finishes.
    run_id_str = f"{topic_run_id}:{phase}"
    eligible = (
        phase == "crawl" and run.status == TopicRunStatus.pending
    ) or (
        phase == "analyze"
        and run.status
        in {
            TopicRunStatus.discovering_sources,
            TopicRunStatus.ingesting,
            TopicRunStatus.needs_review,
            TopicRunStatus.partial_success,
            TopicRunStatus.failed,
        }
    ) or (
        phase == "full" and run.status == TopicRunStatus.pending
    )
    if eligible:
        with _started_lock:
            if run_id_str not in _started_runs:
                _started_runs.add(run_id_str)
                _kick_off_background(topic_run_id, phase)
    return run.status.value


def _read_state(topic_run_id: UUID) -> dict:
    """Open a fresh session and read the current run state."""
    db = SessionLocal()
    try:
        run = topic_run_service.topic_run_or_404(db, topic_run_id)
        return {
            "status": run.status.value,
            "stages": list((run.topic_metadata or {}).get("stages") or []),
            "counts": {
                "rawItems": run.raw_items_count,
                "claims": run.claims_count,
                "evidence": run.evidence_count,
                "events": run.events_count,
                "graphNodes": run.graph_nodes_count,
                "graphEdges": run.graph_edges_count,
            },
            "errorMessage": run.error_message,
        }
    finally:
        db.close()


def _read_new_raw_items(topic_run_id: UUID, since_count: int) -> list[dict]:
    """Read RawItems bound to this run that are newer than ``since_count``."""
    db = SessionLocal()
    try:
        bindings = (
            db.query(TopicRunRawItem)
            .filter(TopicRunRawItem.topic_run_id == topic_run_id)
            .order_by(TopicRunRawItem.created_at)
            .offset(since_count)
            .all()
        )
        out: list[dict] = []
        for binding in bindings:
            raw: RawItem = binding.raw_item
            md = raw.ingestion_metadata or {}
            # Discovery items have evidenceRole pre-computed at ingestion time.
            # For legacy items, derive on the fly from the source's registry so
            # the UI always has a role label.
            role = md.get("evidenceRole")
            if not role and raw.source is not None:
                from app.services.ingestion.evidence_role import derive_role
                role = derive_role(raw.source, raw.source.registry).as_dict()
            out.append(
                {
                    "id": str(raw.id),
                    "title": raw.title,
                    "url": raw.url,
                    "snippet": (raw.snippet or "")[:240],
                    "sourceType": raw.source_type.value,
                    "sourceName": raw.source.name if raw.source else None,
                    "publishedAt": raw.published_at.isoformat() if raw.published_at else None,
                    "discoveryQuery": binding.discovery_query,
                    "evidenceRole": role,
                    "discoveryCategory": md.get("discoveryCategory"),
                    "publisher": md.get("publisher"),
                }
            )
        return out
    finally:
        db.close()


def _sse(event: str, payload: dict) -> bytes:
    """Format an SSE record."""
    return f"event: {event}\ndata: {json.dumps(payload, default=str, ensure_ascii=False)}\n\n".encode("utf-8")


async def _event_stream(topic_run_id: UUID, phase: str) -> AsyncIterator[bytes]:
    """Stream pipeline progress for the given phase.

    Per-phase terminal detection:
      * crawl   — ends when audit log contains a stage ``crawl`` with status
                  ``succeeded`` (or run reaches a hard terminal).
      * analyze — ends on the standard terminal statuses.
      * full    — ends on the standard terminal statuses.
    """
    yield _sse("hello", {"topicRunId": str(topic_run_id), "phase": phase})

    emitted_stage_count = 0
    emitted_raw_count = 0
    last_status: str | None = None
    last_counts: dict | None = None
    timeout = 600  # 10 min safety cap
    elapsed = 0.0
    poll = 0.5

    while elapsed < timeout:
        state = _read_state(topic_run_id)

        # New stages
        stages = state["stages"]
        crawl_done = False
        if len(stages) > emitted_stage_count:
            for stage in stages[emitted_stage_count:]:
                yield _sse("stage", stage)
                if stage.get("stage") == "crawl" and stage.get("status") == "succeeded":
                    crawl_done = True
            emitted_stage_count = len(stages)

        # New raw items (cards in the UI as they're crawled)
        new_raws = _read_new_raw_items(topic_run_id, emitted_raw_count)
        for raw in new_raws:
            yield _sse("raw_item", raw)
        emitted_raw_count += len(new_raws)

        # Counts snapshot
        if state["counts"] != last_counts:
            yield _sse("counts", state["counts"])
            last_counts = state["counts"]

        # Status changes
        if state["status"] != last_status:
            yield _sse("status", {"status": state["status"]})
            last_status = state["status"]

        # Phase-aware terminal
        if phase == "crawl":
            if crawl_done or state["status"] in TERMINAL_STATUSES:
                yield _sse(
                    "terminal",
                    {
                        "phase": "crawl",
                        "status": state["status"],
                        "counts": state["counts"],
                        "rawItemsCount": state["counts"]["rawItems"],
                        "errorMessage": state["errorMessage"],
                    },
                )
                return
        else:
            if state["status"] in TERMINAL_STATUSES:
                yield _sse(
                    "terminal",
                    {
                        "phase": phase,
                        "status": state["status"],
                        "counts": state["counts"],
                        "errorMessage": state["errorMessage"],
                    },
                )
                return

        await asyncio.sleep(poll)
        elapsed += poll

    yield _sse("timeout", {"after": timeout, "phase": phase})


@router.get("/{topic_run_id}/stream")
def stream_topic_run(
    topic_run_id: UUID,
    phase: Literal["crawl", "analyze", "full"] = Query("full"),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Stream pipeline progress over SSE.

    Pass ``?phase=crawl`` to run only ingestion, or ``?phase=analyze`` to run
    extraction/scoring/clustering/graph/report after a previous crawl. The
    default ``?phase=full`` is the legacy end-to-end behaviour.
    """
    _ensure_started(db, topic_run_id, phase)
    return StreamingResponse(
        _event_stream(topic_run_id, phase),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-store",
            "X-Accel-Buffering": "no",  # disable proxy buffering
            "Connection": "keep-alive",
        },
    )
