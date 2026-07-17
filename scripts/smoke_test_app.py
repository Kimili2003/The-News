#!/usr/bin/env python3
"""End-to-end smoke test for the full app.

Drives the backend HTTP API to verify the complete Step 12A topic-intelligence
workflow for the topic ``具身智能`` against the running backend at
``BACKEND_URL`` (default ``http://localhost:8000``).

Exits with status 0 if every check passes, non-zero otherwise. Prints a
human-readable summary so it is also useful in interactive use.

Usage::

    python scripts/smoke_test_app.py [--topic '具身智能'] [--base http://localhost:8000]
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from typing import Any


class CheckError(RuntimeError):
    pass


def _request(method: str, base: str, path: str, payload: dict | None = None) -> tuple[int, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        base + path,
        data=data,
        method=method,
        headers={"Accept": "application/json", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            body = resp.read().decode("utf-8")
            return resp.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8")
        try:
            return exc.code, json.loads(body)
        except json.JSONDecodeError:
            return exc.code, {"raw": body}


def _expect(actual: int, expected: int, label: str) -> None:
    if actual != expected:
        raise CheckError(f"{label}: expected HTTP {expected}, got {actual}")


def run_topic_workflow(base: str, topic: str) -> dict:
    checks: list[tuple[str, str]] = []  # (label, status)

    # 1. Health
    status, _ = _request("GET", base, "/health")
    _expect(status, 200, "GET /health")
    checks.append(("health", "PASS"))

    # 2. Create topic run
    status, created = _request("POST", base, "/api/topic-runs", {"topic": topic})
    _expect(status, 201, "POST /api/topic-runs")
    run_id = created["topicRun"]["id"]
    checks.append((f"create topic run ({run_id[:8]})", "PASS"))

    # 3. Start pipeline (synchronous in current build)
    status, started = _request("POST", base, f"/api/topic-runs/{run_id}/start")
    _expect(status, 200, f"POST /api/topic-runs/{run_id}/start")
    run = started["topicRun"]
    counts = (
        f"raw={run['rawItemsCount']} claims={run['claimsCount']} "
        f"evidence={run['evidenceCount']} events={run['eventsCount']} "
        f"graph={run['graphNodesCount']}n/{run['graphEdgesCount']}e"
    )
    if run["status"] not in {"completed", "needs_review", "partial_success"}:
        raise CheckError(f"unexpected terminal status: {run['status']} {counts}")
    checks.append((f"start pipeline -> {run['status']} ({counts})", "PASS"))

    # 4. Subroutes — every link in the topic run UI must respond 200
    for sub in (
        "status", "raw-items", "events", "claims", "evidence", "entities",
        "evidence-gaps", "report", "graph", "evaluation",
    ):
        status, _ = _request("GET", base, f"/api/topic-runs/{run_id}/{sub}")
        _expect(status, 200, f"GET .../{sub}")
        checks.append((f"GET .../{sub}", "PASS"))

    # 5. Report shape — must include citations referencing real evidence ids
    status, report_resp = _request("GET", base, f"/api/topic-runs/{run_id}/report")
    _expect(status, 200, "GET .../report")
    report = report_resp["report"]
    if not report.get("citations"):
        raise CheckError("report has no citations")
    first = report["citations"][0]
    if not first.get("evidenceId"):
        raise CheckError("citation missing evidenceId")
    checks.append((f"report has {len(report['citations'])} citation(s)", "PASS"))

    # 6. Required report sections present (even if empty list)
    required_sections = {
        "executiveSummary", "confirmedFindings", "reportedClaims",
        "communitySignals", "disputedPoints", "evidenceGaps",
        "keyEntities", "limitations", "citations",
    }
    missing = [s for s in required_sections if s not in report]
    if missing:
        raise CheckError(f"report missing sections: {missing}")
    checks.append(("all required report sections present", "PASS"))

    # 7. Graph shape
    status, graph_resp = _request("GET", base, f"/api/topic-runs/{run_id}/graph")
    _expect(status, 200, "GET .../graph")
    graph = graph_resp["graph"]
    node_types = {n["type"] for n in graph["nodes"]}
    if "topic" not in node_types:
        raise CheckError("graph missing topic node")
    checks.append((
        f"graph has {len(graph['nodes'])} nodes across types: "
        + ",".join(sorted(node_types)),
        "PASS",
    ))

    # 8. GraphRAG returns either citations or a clear insufficient signal
    status, rag = _request(
        "POST", base, f"/api/topic-runs/{run_id}/graphrag",
        {"question": "What evidence is available?"},
    )
    _expect(status, 200, "POST .../graphrag")
    if rag.get("status") not in {"answered_with_evidence_paths", "partial_success", "insufficient_evidence"}:
        raise CheckError(f"unexpected graphrag status: {rag.get('status')}")
    cits = rag.get("citations") or []
    checks.append((
        f"graphrag -> {rag.get('status')} with {len(cits)} citation(s)",
        "PASS",
    ))

    # 9. Seed leakage guard — no [DEV SEED] strings in user-facing output
    blob = json.dumps([report, graph, rag], ensure_ascii=False)
    if "[DEV SEED]" in blob:
        raise CheckError("seed marker [DEV SEED] leaked into user-facing output")
    checks.append(("no seed leakage", "PASS"))

    return {"run_id": run_id, "checks": checks, "status": run["status"]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--topic", default="具身智能")
    parser.add_argument("--base", default="http://localhost:8000")
    args = parser.parse_args()

    print(f"smoke test: base={args.base} topic={args.topic!r}")
    print("─" * 70)
    try:
        result = run_topic_workflow(args.base.rstrip("/"), args.topic)
    except CheckError as exc:
        print(f"FAIL: {exc}")
        return 1
    except urllib.error.URLError as exc:
        print(f"FAIL: cannot reach backend ({exc}). Is uvicorn running on {args.base}?")
        return 2

    for label, status in result["checks"]:
        print(f"  [{status}] {label}")
    print("─" * 70)
    print(f"OK — terminal status: {result['status']}, run_id={result['run_id']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
