"""Server-Sent Events streaming for live topic-run pipeline progress.

The synchronous ``POST /api/topic-runs/:id/start`` endpoint blocks until the
whole pipeline finishes. For a real-time UI we need to (a) launch the pipeline
in the background and (b) emit each new audit entry as an SSE event.

The frontend first starts a phase with
``POST /api/topic-runs/:id/stream/start`` and then opens an ``EventSource``
against ``/api/topic-runs/:id/stream``. The observer endpoint:
  * never starts or mutates the pipeline, so native EventSource reconnects are
    safe;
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
import time
from collections.abc import AsyncIterator
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.api.errors import api_error
from app.db.session import SessionLocal
from app.models import RawItem, TopicRunRawItem, TopicRunStatus
from app.services.topic_intelligence import topic_run_service

router = APIRouter(prefix="/topic-runs", tags=["topic-runs"])

TERMINAL_STATUSES = {
    TopicRunStatus.completed.value,
    TopicRunStatus.needs_review.value,
    TopicRunStatus.partial_success.value,
    TopicRunStatus.failed.value,
    TopicRunStatus.cancelled.value,
}

# Track which runs we've already kicked off in a worker thread so a refreshed
# EventSource connection does not start the pipeline twice.
_started_runs: set[str] = set()
_started_lock = threading.Lock()
_executor: ThreadPoolExecutor | None = None
_executor_lock = threading.Lock()
BACKGROUND_WORKERS = 4
BACKGROUND_QUEUE_CAPACITY = BACKGROUND_WORKERS * 2
_background_capacity = threading.BoundedSemaphore(BACKGROUND_QUEUE_CAPACITY)
SSE_RETRY_MILLISECONDS = 1500
SSE_HEARTBEAT_SECONDS = 15.0


def startup_background_tasks() -> None:
    """Create the bounded worker pool used by topic-run phases."""
    global _executor
    with _executor_lock:
        if _executor is None:
            _executor = ThreadPoolExecutor(
                max_workers=BACKGROUND_WORKERS,
                thread_name_prefix="topic-run",
            )


def shutdown_background_tasks() -> None:
    """Stop accepting work and wait for active phases during app shutdown."""
    global _executor
    with _executor_lock:
        executor, _executor = _executor, None
    if executor is not None:
        executor.shutdown(wait=True, cancel_futures=True)
    # Queued futures cancelled by shutdown never enter ``_runner`` and
    # therefore cannot release their own process-local duplicate guards.
    with _started_lock:
        _started_runs.clear()


def _background_executor() -> ThreadPoolExecutor:
    startup_background_tasks()
    with _executor_lock:
        if _executor is None:  # pragma: no cover - guarded by startup above
            raise RuntimeError("Topic-run worker pool is unavailable.")
        return _executor


def _kick_off_background(topic_run_id: UUID, phase: str) -> Future[None]:
    """Run a topic run phase in a worker thread.

    ``phase`` selects which sub-pipeline to execute:
      * ``crawl`` — planning + source planning + ingestion only
      * ``analyze`` — extraction + scoring + clustering + graph + report + eval
      * ``full`` — both phases back-to-back (legacy ``start_topic_run``)
    """

    def _runner() -> None:
        db = SessionLocal()
        run_key = f"{topic_run_id}:{phase}"
        try:
            if phase == "crawl":
                topic_run_service.crawl_topic_run(db, topic_run_id)
            elif phase == "analyze":
                topic_run_service.analyze_topic_run(db, topic_run_id)
            else:
                topic_run_service.start_topic_run(db, topic_run_id)
        except HTTPException:
            # A rejected phase transition (for example, a concurrent analyze
            # request) is a caller conflict, not a pipeline failure. The
            # service intentionally leaves the current run untouched.
            pass
        except Exception as exc:  # noqa: BLE001
            # Service entry points record failures themselves. Keep this
            # fallback for errors raised before they reach the service guard.
            topic_run_service._record_pipeline_failure(
                db,
                topic_run_id,
                phase=phase,
                exc=exc,
            )
        finally:
            db.close()
            with _started_lock:
                _started_runs.discard(run_key)

    if not _background_capacity.acquire(blocking=False):
        raise RuntimeError("Topic-run worker queue is full.")
    try:
        future = _background_executor().submit(_runner)
    except RuntimeError:
        _background_capacity.release()
        raise
    future.add_done_callback(lambda _: _background_capacity.release())
    return future


def _ensure_started(db: Session, topic_run_id: UUID, phase: str) -> bool:
    """Kick off the requested phase once and report whether it was started."""
    run = topic_run_service.topic_run_or_404(db, topic_run_id)
    # Reset the started-runs registry per phase so we can re-stream the
    # analyze phase after a crawl finishes.
    run_id_str = f"{topic_run_id}:{phase}"
    was_cancelled = bool((run.topic_metadata or {}).get("cancelRequested"))
    stages = list((run.topic_metadata or {}).get("stages") or [])
    crawl_complete = any(entry.get("stage") == "crawl" and entry.get("status") == "succeeded" for entry in stages)
    eligible = (
        (
            phase == "crawl"
            and run.status
            in {
                TopicRunStatus.pending,
                TopicRunStatus.needs_review,
                TopicRunStatus.partial_success,
                TopicRunStatus.failed,
            }
            and not was_cancelled
        )
        or (
            phase == "analyze"
            and run.status == TopicRunStatus.ingesting
            and crawl_complete
            and run.raw_items_count > 0
            and not was_cancelled
        )
        or (phase == "full" and run.status == TopicRunStatus.pending)
    )
    started = False
    should_start = False
    if eligible:
        with _started_lock:
            if run_id_str not in _started_runs:
                _started_runs.add(run_id_str)
                should_start = True
    if should_start:
        try:
            _kick_off_background(topic_run_id, phase)
        except RuntimeError:
            with _started_lock:
                _started_runs.discard(run_id_str)
            raise api_error(
                503,
                "TOPIC_RUN_WORKERS_UNAVAILABLE",
                "TopicRun workers are temporarily unavailable.",
                {"phase": phase},
            ) from None
        started = True
    return started


def _read_state(topic_run_id: UUID) -> dict:
    """Open a fresh session and read the current run state."""
    db = SessionLocal()
    try:
        run = topic_run_service.topic_run_or_404(db, topic_run_id)
        return {
            "status": run.status.value,
            "stages": list((run.topic_metadata or {}).get("stages") or []),
            "progress": (run.topic_metadata or {}).get("progress"),
            "counts": {
                "rawItems": run.raw_items_count,
                "claims": run.claims_count,
                "evidence": run.evidence_count,
                "events": run.events_count,
                "graphNodes": run.graph_nodes_count,
                "graphEdges": run.graph_edges_count,
            },
            "errorMessage": run.error_message,
            "warnings": list((run.topic_metadata or {}).get("warnings") or []),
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
            .order_by(TopicRunRawItem.created_at, TopicRunRawItem.id)
            .offset(since_count)
            .all()
        )
        out: list[dict] = []
        for binding in bindings:
            raw: RawItem = binding.raw_item
            md = raw.ingestion_metadata or {}
            binding_md = binding.discovery_metadata if isinstance(binding.discovery_metadata, dict) else {}
            observations = binding_md.get("observations")
            first_observation = (
                observations[0] if isinstance(observations, list) and observations and isinstance(observations[0], dict) else {}
            )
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
                    "discoveryQuery": (binding.discovery_query or first_observation.get("query")),
                    "evidenceRole": role,
                    "discoveryCategory": first_observation.get("category"),
                    "publisher": md.get("publisher"),
                }
            )
        return out
    finally:
        db.close()


def _sse(event: str, payload: dict) -> bytes:
    """Format an SSE record."""
    return f"event: {event}\ndata: {json.dumps(payload, default=str, ensure_ascii=False)}\n\n".encode("utf-8")


async def _event_stream(
    topic_run_id: UUID,
    phase: str,
    *,
    restarted: bool = False,
) -> AsyncIterator[bytes]:
    """Stream pipeline progress for the given phase.

    Per-phase terminal detection:
      * crawl   — ends when audit log contains a stage ``crawl`` with status
                  ``succeeded`` (or run reaches a hard terminal).
      * analyze — ends on the standard terminal statuses.
      * full    — ends on the standard terminal statuses.
    """
    # Tell native EventSource clients how quickly to retry a broken connection.
    # Reconnected observers replay current state; starting work remains an
    # explicit POST and therefore cannot be duplicated by a browser reconnect.
    yield f"retry: {SSE_RETRY_MILLISECONDS}\n\n".encode("utf-8")
    yield _sse("hello", {"topicRunId": str(topic_run_id), "phase": phase})
    last_emit = time.monotonic()

    initial_state = _read_state(topic_run_id)
    emitted_stage_count = len(initial_state["stages"]) if restarted else 0
    if phase == "analyze" and not restarted:
        for index, stage in enumerate(initial_state["stages"]):
            if stage.get("stage") == "crawl" and stage.get("status") == "succeeded":
                emitted_stage_count = index + 1
    emitted_raw_count = initial_state["counts"]["rawItems"] if phase == "analyze" else 0
    last_status: str | None = None
    last_counts: dict | None = None
    initial_progress = initial_state["progress"]
    # A newly opened analyze stream can observe the previous crawl's 100%
    # snapshot before the worker writes its first analysis checkpoint. Do not
    # emit that stale phase and make the UI jump from 100% back to extraction.
    last_progress: dict | None = initial_progress if isinstance(initial_progress, dict) and initial_progress.get("phase") != phase else None
    timeout = 600  # 10 min safety cap
    elapsed = 0.0
    poll = 0.5

    while elapsed < timeout:
        emitted = False
        state = _read_state(topic_run_id)
        if restarted and state["status"] not in TERMINAL_STATUSES:
            restarted = False

        # New stages
        stages = state["stages"]
        crawl_done = False
        if len(stages) > emitted_stage_count:
            for stage in stages[emitted_stage_count:]:
                yield _sse("stage", stage)
                emitted = True
                if stage.get("stage") == "crawl" and stage.get("status") == "succeeded":
                    crawl_done = True
            emitted_stage_count = len(stages)

        # New raw items (cards in the UI as they're crawled)
        new_raws = _read_new_raw_items(topic_run_id, emitted_raw_count)
        for raw in new_raws:
            yield _sse("raw_item", raw)
            emitted = True
        emitted_raw_count += len(new_raws)

        # Counts snapshot
        if state["counts"] != last_counts:
            yield _sse("counts", state["counts"])
            emitted = True
            last_counts = state["counts"]

        # Compact progress snapshot. Unlike audit stages this is replaced in
        # place, so item-level updates remain cheap to poll and stream.
        if state["progress"] and state["progress"] != last_progress:
            yield _sse("progress", state["progress"])
            emitted = True
            last_progress = state["progress"]

        # Status changes
        if state["status"] != last_status:
            yield _sse("status", {"status": state["status"]})
            emitted = True
            last_status = state["status"]

        # Phase-aware terminal
        if phase == "crawl":
            progress = state["progress"] or {}
            crawl_progress_done = (
                progress.get("phase") == "crawl" and progress.get("stage") == "complete" and int(progress.get("percent") or 0) >= 100
            )
            if ((crawl_done or crawl_progress_done) and not restarted) or (
                state["status"] in TERMINAL_STATUSES and (not restarted or elapsed >= 1.0)
            ):
                yield _sse(
                    "terminal",
                    {
                        "phase": "crawl",
                        "status": state["status"],
                        "counts": state["counts"],
                        "rawItemsCount": state["counts"]["rawItems"],
                        "errorMessage": state["errorMessage"],
                        "warnings": state["warnings"],
                        "discovery": _latest_discovery_summary(state["stages"]),
                    },
                )
                return
        else:
            if state["status"] in TERMINAL_STATUSES and (not restarted or elapsed >= 1.0):
                yield _sse(
                    "terminal",
                    {
                        "phase": phase,
                        "status": state["status"],
                        "counts": state["counts"],
                        "errorMessage": state["errorMessage"],
                        "warnings": state["warnings"],
                        "discovery": _latest_discovery_summary(state["stages"]),
                    },
                )
                return

        now = time.monotonic()
        if emitted:
            last_emit = now
        elif now - last_emit >= SSE_HEARTBEAT_SECONDS:
            yield b": heartbeat\n\n"
            last_emit = now

        await asyncio.sleep(poll)
        elapsed += poll

    yield _sse("timeout", {"after": timeout, "phase": phase})


def _latest_discovery_summary(stages: list[dict]) -> dict | None:
    for entry in reversed(stages):
        if entry.get("stage") == "discovery" and entry.get("status") in {"succeeded", "partial", "failed", "blocked"}:
            details = entry.get("details")
            return details if isinstance(details, dict) else None
    return None


@router.post(
    "/{topic_run_id}/stream/start",
    status_code=status.HTTP_202_ACCEPTED,
)
def start_topic_run_stream(
    topic_run_id: UUID,
    phase: Literal["crawl", "analyze", "full"] = Query("full"),
    db: Session = Depends(get_db),
) -> dict:
    """Start one pipeline phase explicitly.

    Keeping this mutation on POST means EventSource reconnects can safely
    observe the same run without launching duplicate work.
    """
    started = _ensure_started(db, topic_run_id, phase)
    run = topic_run_service.topic_run_or_404(db, topic_run_id)
    run_key = f"{topic_run_id}:{phase}"
    with _started_lock:
        already_running = run_key in _started_runs
    if not started and not already_running and run.status.value not in TERMINAL_STATUSES:
        raise api_error(
            409,
            "TOPIC_RUN_PHASE_NOT_READY",
            f"The {phase} phase cannot start from the current run state.",
            {"phase": phase, "status": run.status.value},
        )
    return {
        "topicRunId": str(topic_run_id),
        "phase": phase,
        "started": started,
        "status": run.status.value,
    }


@router.get("/{topic_run_id}/stream")
def stream_topic_run(
    topic_run_id: UUID,
    phase: Literal["crawl", "analyze", "full"] = Query("full"),
    restarted: bool = Query(False),
) -> StreamingResponse:
    """Observe pipeline progress over SSE without starting or mutating it.

    The short validation session is closed before the streaming response starts;
    each state snapshot uses its own short-lived session.
    """
    db = SessionLocal()
    try:
        topic_run_service.topic_run_or_404(db, topic_run_id)
    finally:
        db.close()
    return StreamingResponse(
        _event_stream(topic_run_id, phase, restarted=restarted),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-store, no-transform",
            "X-Accel-Buffering": "no",  # disable proxy buffering
            "Connection": "keep-alive",
        },
    )
