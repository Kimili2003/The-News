#!/usr/bin/env python3
"""Smoke-test a running THENEWS backend with only the Python standard library.

The default mode is safe and does not contact external providers. Pass
``--live`` to exercise collection, analysis, reporting, and GraphRAG against
the configured real-time connectors.

Examples::

    python scripts/smoke_test_app.py
    python scripts/smoke_test_app.py --live --topic "C2PA provenance"
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


class CheckError(RuntimeError):
    """Raised when the running application violates a smoke-test contract."""


def _request(
    method: str,
    base: str,
    path: str,
    payload: dict | None = None,
) -> tuple[int, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        base + path,
        data=data,
        method=method,
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = response.read().decode("utf-8")
            return response.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8")
        try:
            return exc.code, json.loads(body)
        except json.JSONDecodeError:
            return exc.code, {"raw": body[:500]}


def _expect(actual: int, expected: int, label: str) -> None:
    if actual != expected:
        raise CheckError(f"{label}: expected HTTP {expected}, got {actual}")


def _wait_for(
    base: str,
    run_id: str,
    predicate,
    *,
    timeout_seconds: float,
    label: str,
) -> dict:
    deadline = time.monotonic() + timeout_seconds
    latest: dict = {}
    while time.monotonic() < deadline:
        status, payload = _request(
            "GET",
            base,
            f"/api/topic-runs/{run_id}/status",
        )
        _expect(status, 200, f"GET topic-run status while waiting for {label}")
        latest = payload
        if predicate(payload):
            return payload
        if payload.get("status") in {"failed", "cancelled"}:
            raise CheckError(
                f"{label} entered {payload.get('status')}: "
                f"{payload.get('errorMessage') or 'no error detail'}"
            )
        time.sleep(0.2)
    progress = latest.get("progress") or {}
    raise CheckError(
        f"timed out waiting for {label}; last progress was "
        f"{progress.get('phase')}/{progress.get('stage')} "
        f"at {progress.get('percent')}%"
    )


def _check_health_and_capabilities(base: str) -> tuple[list[tuple[str, str]], dict]:
    checks: list[tuple[str, str]] = []
    status, liveness = _request("GET", base, "/health/live")
    _expect(status, 200, "GET /health/live")
    if liveness.get("status") != "ok":
        raise CheckError(f"unexpected liveness payload: {liveness}")

    status, readiness = _request("GET", base, "/health/ready")
    _expect(status, 200, "GET /health/ready")
    if readiness.get("status") != "ready" or readiness.get("database") != "ok":
        raise CheckError(f"unexpected readiness payload: {readiness}")
    checks.append(("backend and database readiness", "PASS"))

    status, capabilities = _request(
        "GET",
        base,
        "/api/topic-runs/discovery-categories",
    )
    _expect(status, 200, "GET discovery categories")
    if not capabilities.get("items"):
        raise CheckError("backend returned no discovery categories")
    checks.append(
        (
            f"{len(capabilities['items'])} discovery categories advertised",
            "PASS",
        )
    )
    return checks, capabilities


def run_readiness_workflow(base: str, topic: str) -> dict:
    checks, capabilities = _check_health_and_capabilities(base)
    status, created = _request(
        "POST",
        base,
        "/api/topic-runs",
        {"topic": topic, "sourceTypes": [], "sourceCategories": []},
    )
    _expect(status, 201, "POST /api/topic-runs")
    run_id = created["topicRun"]["id"]
    checks.append((f"create isolated topic run ({run_id[:8]})", "PASS"))

    status, cancelled = _request(
        "POST",
        base,
        f"/api/topic-runs/{run_id}/cancel",
    )
    _expect(status, 200, "POST topic-run cancel")
    if cancelled["topicRun"]["status"] != "cancelled":
        raise CheckError("readiness run did not reach cancelled")

    status, cancelled_again = _request(
        "POST",
        base,
        f"/api/topic-runs/{run_id}/cancel",
    )
    _expect(status, 200, "POST topic-run cancel again")
    if cancelled_again["topicRun"]["status"] != "cancelled":
        raise CheckError("repeated cancellation changed the terminal state")
    checks.append(("cancel is terminal and idempotent", "PASS"))

    return {
        "run_id": run_id,
        "checks": checks,
        "status": "ready",
        "real_ingestion_enabled": capabilities.get("realIngestionEnabled"),
    }


def run_live_workflow(
    base: str,
    topic: str,
    categories: list[str],
    timeout_seconds: float,
) -> dict:
    checks, capabilities = _check_health_and_capabilities(base)
    if not capabilities.get("realIngestionEnabled"):
        raise CheckError("--live requires REAL_INGESTION_ENABLED=true in the backend")

    advertised = {item["key"]: item for item in capabilities["items"]}
    unavailable = [
        category
        for category in categories
        if category not in advertised or not advertised[category].get("ready")
    ]
    if unavailable:
        raise CheckError(
            "requested categories are unavailable: " + ", ".join(unavailable)
        )

    status, created = _request(
        "POST",
        base,
        "/api/topic-runs",
        {
            "topic": topic,
            "sourceTypes": [],
            "sourceCategories": categories,
        },
    )
    _expect(status, 201, "POST /api/topic-runs")
    run_id = created["topicRun"]["id"]
    checks.append((f"create live topic run ({run_id[:8]})", "PASS"))

    query = urllib.parse.urlencode({"phase": "crawl"})
    status, started = _request(
        "POST",
        base,
        f"/api/topic-runs/{run_id}/stream/start?{query}",
    )
    _expect(status, 202, "POST crawl start")
    if not started.get("started"):
        raise CheckError("crawl runner did not start")
    checks.append(("crawl runner accepted exactly once", "PASS"))

    crawled = _wait_for(
        base,
        run_id,
        lambda payload: (
            (payload.get("progress") or {}).get("phase") == "crawl"
            and (payload.get("progress") or {}).get("stage") == "complete"
        ),
        timeout_seconds=timeout_seconds,
        label="crawl completion",
    )
    raw_count = (crawled.get("counts") or {}).get("rawItems") or 0
    if raw_count <= 0:
        raise CheckError("live crawl completed without any source material")
    checks.append((f"crawl collected {raw_count} source item(s)", "PASS"))

    query = urllib.parse.urlencode({"phase": "analyze"})
    status, started = _request(
        "POST",
        base,
        f"/api/topic-runs/{run_id}/stream/start?{query}",
    )
    _expect(status, 202, "POST analysis start")
    if not started.get("started"):
        raise CheckError("analysis runner did not start")

    analyzed = _wait_for(
        base,
        run_id,
        lambda payload: (
            payload.get("status") in {"completed", "needs_review", "partial_success"}
        ),
        timeout_seconds=timeout_seconds,
        label="analysis completion",
    )
    counts = analyzed.get("counts") or {}
    checks.append(
        (
            (
                "analysis completed "
                f"(claims={counts.get('claims', 0)}, "
                f"evidence={counts.get('evidence', 0)}, "
                f"graph={counts.get('graphNodes', 0)}n/"
                f"{counts.get('graphEdges', 0)}e)"
            ),
            "PASS",
        )
    )

    status, report_response = _request(
        "GET",
        base,
        f"/api/topic-runs/{run_id}/report",
    )
    _expect(status, 200, "GET topic-run report")
    report = report_response["report"]
    citations = report.get("citations") or []
    if not citations or any(not citation.get("evidenceId") for citation in citations):
        raise CheckError("report is missing evidence-backed citations")
    checks.append((f"report contains {len(citations)} citation(s)", "PASS"))

    required_sections = {
        "executiveSummary",
        "confirmedFindings",
        "reportedClaims",
        "communitySignals",
        "disputedPoints",
        "evidenceGaps",
        "keyEntities",
        "limitations",
        "citations",
    }
    missing = sorted(required_sections - report.keys())
    if missing:
        raise CheckError("report missing sections: " + ", ".join(missing))

    status, graph_response = _request(
        "GET",
        base,
        f"/api/topic-runs/{run_id}/graph",
    )
    _expect(status, 200, "GET topic-run graph")
    graph = graph_response["graph"]
    node_types = {node["type"] for node in graph["nodes"]}
    if "topic" not in node_types:
        raise CheckError("graph is missing its topic node")
    checks.append(
        (
            (
                f"graph contains {len(graph['nodes'])} nodes across "
                f"{len(node_types)} type(s)"
            ),
            "PASS",
        )
    )

    status, answer = _request(
        "POST",
        base,
        f"/api/topic-runs/{run_id}/graphrag",
        {"question": "What evidence is available?"},
    )
    _expect(status, 200, "POST topic-run GraphRAG")
    if answer.get("status") not in {
        "answered_with_evidence_paths",
        "partial_success",
        "insufficient_evidence",
    }:
        raise CheckError(f"unexpected GraphRAG status: {answer.get('status')}")
    checks.append((f"GraphRAG returned {answer.get('status')}", "PASS"))

    visible_output = json.dumps(
        [report, graph, answer],
        ensure_ascii=False,
    )
    if "[DEV SEED]" in visible_output:
        raise CheckError("development seed data leaked into live output")
    checks.append(("no development-fixture leakage", "PASS"))

    return {
        "run_id": run_id,
        "checks": checks,
        "status": analyzed["status"],
        "real_ingestion_enabled": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--base",
        default="http://127.0.0.1:8000",
        help="Backend origin (default: %(default)s)",
    )
    parser.add_argument(
        "--topic",
        default="retrieval-augmented generation provenance",
    )
    parser.add_argument(
        "--live",
        action="store_true",
        help="Exercise configured external providers and the full pipeline",
    )
    parser.add_argument(
        "--categories",
        default="news,encyclopedia",
        help="Comma-separated live categories (default: %(default)s)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=120,
        help="Maximum seconds per live phase (default: %(default)s)",
    )
    args = parser.parse_args()

    base = args.base.rstrip("/")
    categories = [
        value.strip() for value in args.categories.split(",") if value.strip()
    ]
    mode = "live" if args.live else "readiness"
    print(f"THENEWS smoke test · {mode} · {base}")
    print("─" * 72)
    try:
        if args.live:
            result = run_live_workflow(
                base,
                args.topic,
                categories,
                args.timeout,
            )
        else:
            result = run_readiness_workflow(base, args.topic)
    except CheckError as exc:
        print(f"FAIL: {exc}")
        return 1
    except urllib.error.URLError as exc:
        print(f"FAIL: cannot reach backend ({exc.reason})")
        return 2

    for label, status in result["checks"]:
        print(f"  [{status}] {label}")
    print("─" * 72)
    print(
        f"OK · status={result['status']} · run={result['run_id']} · "
        f"real_ingestion={result['real_ingestion_enabled']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
