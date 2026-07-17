"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import {
  createTopicRunOnly,
  getIntelligenceGraph,
  getTopicRunGraph,
  getTopicRunReport,
  getTopicRunStatus,
  startTopicRun
} from "@/lib/api/intelligence";
import type {
  IntelligenceGraphEdge,
  IntelligenceGraphNode,
  IntelligenceGraphResponse,
  IntelligenceNodeType,
  TopicRunItem,
  TopicRunStageEntry,
  TopicRunStatus
} from "@/types/intelligence";

type PlacedNode = IntelligenceGraphNode & {
  x: number;
  y: number;
  radius: number;
};

const TYPE_LABELS: Record<IntelligenceNodeType, string> = {
  goal: "Goal",
  topic: "Topic",
  event: "Event",
  claim: "Claim",
  evidence: "Evidence",
  source: "Source",
  raw_item: "Raw",
  entity: "Entity",
  evidence_gap: "Gap"
};

const TYPE_RADIUS: Record<IntelligenceNodeType, number> = {
  goal: 48,
  topic: 48,
  event: 42,
  claim: 36,
  evidence: 32,
  source: 30,
  raw_item: 30,
  entity: 28,
  evidence_gap: 28
};

function shortLabel(value: string, max = 34) {
  return value.length > max ? `${value.slice(0, max - 1)}...` : value;
}

function formatNodeType(value: string) {
  return value.replaceAll("_", " ");
}

function layoutNodes(nodes: IntelligenceGraphNode[], edges: IntelligenceGraphEdge[]): PlacedNode[] {
  const connectedness = new Map<string, number>();
  for (const edge of edges) {
    connectedness.set(edge.source, (connectedness.get(edge.source) ?? 0) + 1);
    connectedness.set(edge.target, (connectedness.get(edge.target) ?? 0) + 1);
  }

  const centerX = 390;
  const centerY = 285;
  const goal = nodes.find((node) => node.nodeType === "goal");
  const others = nodes
    .filter((node) => node.id !== goal?.id)
    .sort((a, b) => (connectedness.get(b.id) ?? 0) - (connectedness.get(a.id) ?? 0));
  const visible = others.slice(0, 34);

  const placed: PlacedNode[] = [];
  if (goal) {
    placed.push({ ...goal, x: centerX, y: centerY, radius: TYPE_RADIUS.goal });
  }

  visible.forEach((node, index) => {
    const ring = index < 10 ? 1 : index < 22 ? 2 : 3;
    const ringIndex = ring === 1 ? index : ring === 2 ? index - 10 : index - 22;
    const ringCount = ring === 1 ? Math.min(10, visible.length) : ring === 2 ? Math.min(12, Math.max(visible.length - 10, 1)) : Math.max(visible.length - 22, 1);
    const angle = -Math.PI / 2 + (Math.PI * 2 * ringIndex) / ringCount + (ring === 2 ? Math.PI / 12 : 0);
    const radius = ring === 1 ? 155 : ring === 2 ? 235 : 305;
    const squash = 0.68;
    placed.push({
      ...node,
      x: centerX + Math.cos(angle) * radius,
      y: centerY + Math.sin(angle) * radius * squash,
      radius: TYPE_RADIUS[node.nodeType]
    });
  });
  return placed;
}

function nodeClass(node: IntelligenceGraphNode) {
  return `graph-node graph-node-${node.nodeType}`;
}

function edgeClass(edge: IntelligenceGraphEdge) {
  return `graph-edge graph-edge-${edge.edgeType}`;
}

function nodeStatus(node: IntelligenceGraphNode) {
  if (node.nodeType === "source" && typeof node.metadata.canConfirmFacts === "boolean") {
    return node.metadata.canConfirmFacts ? "can confirm facts" : "signal/context only";
  }
  return node.status ?? TYPE_LABELS[node.nodeType];
}

export default function IntelligencePage() {
  const [goalInput, setGoalInput] = useState("OpenAI");
  const [submittedGoal, setSubmittedGoal] = useState("OpenAI");
  const [graph, setGraph] = useState<IntelligenceGraphResponse | null>(null);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [topicRun, setTopicRun] = useState<TopicRunItem | null>(null);
  const [topicReport, setTopicReport] = useState<Awaited<ReturnType<typeof getTopicRunReport>>["report"] | null>(null);
  const [topicGraph, setTopicGraph] = useState<Awaited<ReturnType<typeof getTopicRunGraph>>["graph"] | null>(null);
  const [topicRunLoading, setTopicRunLoading] = useState(false);
  const [topicProgressStage, setTopicProgressStage] = useState<TopicRunStatus | null>(null);
  const [topicProgressStages, setTopicProgressStages] = useState<TopicRunStageEntry[]>([]);
  const [topicProgressWarnings, setTopicProgressWarnings] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);

  function load(goal: string) {
    setLoading(true);
    setError(null);
    getIntelligenceGraph(goal)
      .then((response) => {
        setGraph(response);
        setSelectedNodeId(response.nodes.find((node) => node.nodeType !== "goal")?.id ?? response.nodes[0]?.id ?? null);
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    load(submittedGoal);
  }, [submittedGoal]);

  useEffect(() => {
    const nextGoal = goalInput.trim();
    if (!nextGoal || nextGoal === submittedGoal) return;
    const timeout = window.setTimeout(() => setSubmittedGoal(nextGoal), 650);
    return () => window.clearTimeout(timeout);
  }, [goalInput, submittedGoal]);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const nextGoal = goalInput.trim();
    if (nextGoal) setSubmittedGoal(nextGoal);
  }

  async function runTopic() {
    const nextTopic = goalInput.trim();
    if (!nextTopic) return;
    setTopicRunLoading(true);
    setError(null);
    setTopicRun(null);
    setTopicReport(null);
    setTopicGraph(null);
    setTopicProgressStage(null);
    setTopicProgressStages([]);
    setTopicProgressWarnings([]);

    try {
      // 1) Create the TopicRun first so we have an id to track.
      const created = await createTopicRunOnly(nextTopic);
      setTopicRun(created.topicRun);
      setTopicProgressStage(created.topicRun.status);

      // 2) Kick off the pipeline. The backend currently runs the pipeline
      //    synchronously inside this call, so it returns when stages finish.
      //    The progress poller below provides feedback while we wait.
      const terminalStatuses = new Set<TopicRunStatus>(["completed", "needs_review", "partial_success", "failed"]);
      let pollTimer: ReturnType<typeof setInterval> | null = null;
      let stopped = false;
      pollTimer = setInterval(async () => {
        if (stopped) return;
        try {
          const status = await getTopicRunStatus(created.topicRun.id);
          setTopicProgressStage(status.status);
          setTopicProgressStages(status.stages);
          setTopicProgressWarnings(status.warnings);
          if (terminalStatuses.has(status.status)) {
            stopped = true;
            if (pollTimer) clearInterval(pollTimer);
          }
        } catch {
          /* poll errors are non-fatal — the start call below will surface them */
        }
      }, 1500);

      let started;
      try {
        started = await startTopicRun(created.topicRun.id);
      } finally {
        stopped = true;
        if (pollTimer) clearInterval(pollTimer);
      }

      setTopicRun(started.topicRun);
      setTopicProgressStage(started.topicRun.status);

      // 3) Fetch report + graph only if pipeline produced any results.
      const hasOutput = (started.topicRun.claimsCount ?? 0) > 0 || started.topicRun.finalReportId;
      if (hasOutput) {
        const [reportResponse, graphResponse] = await Promise.all([
          getTopicRunReport(created.topicRun.id),
          getTopicRunGraph(created.topicRun.id)
        ]);
        setTopicReport(reportResponse.report);
        setTopicGraph(graphResponse.graph);
      } else {
        // Pipeline finished but produced no claims — try fetching the graph
        // anyway since it always has at least the topic node.
        try {
          const graphResponse = await getTopicRunGraph(created.topicRun.id);
          setTopicGraph(graphResponse.graph);
        } catch {
          /* graph may not exist if the pipeline failed early */
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setTopicRunLoading(false);
    }
  }

  const placedNodes = useMemo(() => (graph ? layoutNodes(graph.nodes, graph.edges) : []), [graph]);
  const placedById = useMemo(() => new Map(placedNodes.map((node) => [node.id, node])), [placedNodes]);
  const visibleEdges = useMemo(() => graph?.edges.filter((edge) => placedById.has(edge.source) && placedById.has(edge.target)) ?? [], [graph, placedById]);
  const selectedNode = placedNodes.find((node) => node.id === selectedNodeId) ?? placedNodes[0] ?? null;
  const selectedEdges = graph?.edges.filter((edge) => edge.source === selectedNode?.id || edge.target === selectedNode?.id) ?? [];

  return (
    <div className="page-stack intelligence-page">
      <section className="page-header intelligence-header">
        <div>
          <h1>Intelligence Graph</h1>
          <p>Start with one goal and inspect how stored events, claims, evidence, sources, and raw items relate to it.</p>
        </div>
      </section>

      <form className="goal-command" onSubmit={submit} aria-label="Goal graph command">
        <label>
          Goal
          <input
            data-testid="intelligence-goal-input"
            value={goalInput}
            onChange={(event) => setGoalInput(event.target.value)}
            placeholder="Search a company, product, paper, policy, or event"
          />
        </label>
        <button data-testid="intelligence-submit" type="submit" disabled={loading}>
          {loading ? "Mapping..." : "Map Goal"}
        </button>
        <button data-testid="topic-run-submit" type="button" disabled={topicRunLoading} onClick={runTopic}>
          {topicRunLoading ? "Running..." : "Run Topic (inline)"}
        </button>
        <a
          data-testid="topic-runs-cta"
          className="link-primary"
          href={`/topic-runs?topic=${encodeURIComponent(goalInput)}`}
          style={{ alignSelf: "center", marginLeft: "0.5rem" }}
        >
          Full report &amp; graph →
        </a>
      </form>

      {loading ? <LoadingState message="Mapping evidence relationships..." /> : null}
      {error ? <ErrorState message={error} onRetry={() => load(submittedGoal)} /> : null}
      {!loading && !error && graph?.nodes.length === 1 ? <EmptyState message="No relationship graph found for this goal." /> : null}

      {topicRunLoading || topicProgressStage ? (
        <section className="topic-progress" data-testid="topic-progress" aria-label="Topic pipeline progress">
          <h2>Topic Pipeline</h2>
          <p>
            Current stage: <strong>{topicProgressStage ?? "queued"}</strong>
            {topicRunLoading ? " (running)" : null}
          </p>
          {topicProgressStages.length ? (
            <ol className="reason-list">
              {topicProgressStages.slice(-8).map((stage, index) => (
                <li key={`${stage.stage}-${stage.at ?? index}`}>
                  <strong>{stage.stage}</strong> · {stage.status}
                  {stage.message ? ` — ${stage.message}` : null}
                </li>
              ))}
            </ol>
          ) : (
            <p className="muted">Waiting for first stage to report…</p>
          )}
          {topicProgressWarnings.length ? (
            <ul className="reason-list warning-text">
              {topicProgressWarnings.map((w, i) => (
                <li key={`w-${i}`}>⚠ {w}</li>
              ))}
            </ul>
          ) : null}
        </section>
      ) : null}

      {!loading && !error && graph ? (
        <>
          <section className="graph-metrics" aria-label="Graph summary" data-testid="intelligence-summary">
            <div>
              <dt>Events</dt>
              <dd>{graph.summary.matchedEvents}</dd>
            </div>
            <div>
              <dt>Claims</dt>
              <dd>{graph.summary.matchedClaims}</dd>
            </div>
            <div>
              <dt>Raw Items</dt>
              <dd>{graph.summary.matchedRawItems}</dd>
            </div>
            <div>
              <dt>Sources</dt>
              <dd>{graph.summary.matchedSources}</dd>
            </div>
            <div>
              <dt>Relations</dt>
              <dd>{graph.summary.relationshipCount}</dd>
            </div>
          </section>

          <section className="intelligence-workspace">
            <div className="graph-board" data-testid="intelligence-graph">
              <svg viewBox="0 0 780 570" role="img" aria-label={`Relationship graph for ${graph.goal}`}>
                <defs>
                  <marker id="arrowhead" markerHeight="8" markerWidth="8" orient="auto" refX="6" refY="3">
                    <path d="M0,0 L0,6 L7,3 z" />
                  </marker>
                </defs>
                {visibleEdges.map((edge) => {
                  const source = placedById.get(edge.source);
                  const target = placedById.get(edge.target);
                  if (!source || !target) return null;
                  return (
                    <line
                      className={edgeClass(edge)}
                      data-testid={`graph-edge-${edge.id}`}
                      key={edge.id}
                      markerEnd="url(#arrowhead)"
                      strokeWidth={1.5 + edge.strength * 2}
                      x1={source.x}
                      x2={target.x}
                      y1={source.y}
                      y2={target.y}
                    />
                  );
                })}
                {placedNodes.map((node) => (
                  <g
                    aria-label={`${TYPE_LABELS[node.nodeType]} ${node.label}`}
                    className={`${nodeClass(node)} ${selectedNodeId === node.id ? "selected" : ""}`}
                    data-testid={`graph-node-${node.id}`}
                    key={node.id}
                    onClick={() => setSelectedNodeId(node.id)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" || event.key === " ") setSelectedNodeId(node.id);
                    }}
                    role="button"
                    tabIndex={0}
                    transform={`translate(${node.x} ${node.y})`}
                  >
                    <circle r={node.radius} />
                    <text className="node-kind" textAnchor="middle" y={-4}>
                      {TYPE_LABELS[node.nodeType]}
                    </text>
                    <text className="node-label" textAnchor="middle" y={13}>
                      {shortLabel(node.label, node.nodeType === "goal" ? 22 : 18)}
                    </text>
                  </g>
                ))}
              </svg>
            </div>

            <aside className="graph-inspector" data-testid="intelligence-inspector">
              {selectedNode ? (
                <>
                  <div className="badge-row">
                    <span className={`badge graph-type-${selectedNode.nodeType}`}>{formatNodeType(selectedNode.nodeType)}</span>
                    <span className="badge raw-review">{nodeStatus(selectedNode)}</span>
                  </div>
                  <h2>{selectedNode.label}</h2>
                  {selectedNode.description ? <p>{selectedNode.description}</p> : null}
                  <dl className="inspector-meta">
                    {selectedNode.score !== null && selectedNode.score !== undefined ? (
                      <div>
                        <dt>Score</dt>
                        <dd>{Math.round(selectedNode.score)}</dd>
                      </div>
                    ) : null}
                    {selectedNode.sourceType ? (
                      <div>
                        <dt>Source Type</dt>
                        <dd>{selectedNode.sourceType}</dd>
                      </div>
                    ) : null}
                    {selectedNode.refId ? (
                      <div>
                        <dt>Record</dt>
                        <dd>{selectedNode.refId.slice(0, 8)}</dd>
                      </div>
                    ) : null}
                  </dl>
                  {selectedNode.url ? (
                    <a className="primary-button inspector-link" href={selectedNode.url} target="_blank" rel="noreferrer">
                      Open Source
                    </a>
                  ) : null}
                  <section>
                    <h3>Relations</h3>
                    {selectedEdges.length ? (
                      <ul className="relation-list">
                        {selectedEdges.slice(0, 8).map((edge) => (
                          <li key={edge.id}>
                            <strong>{edge.label}</strong>
                            <span>{edge.explanation}</span>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="muted">No direct relations for this node.</p>
                    )}
                  </section>
                </>
              ) : null}
            </aside>
          </section>

          <section className="graph-notes">
            <div>
              <h2>Limits</h2>
              <ul className="reason-list">
                {graph.summary.limitations.map((limitation) => (
                  <li key={limitation}>{limitation}</li>
                ))}
              </ul>
            </div>
            <div>
              <h2>Suggested Questions</h2>
              {graph.suggestedQuestions.length ? (
                <ul className="reason-list">
                  {graph.suggestedQuestions.map((question) => (
                    <li key={question}>{question}</li>
                  ))}
                </ul>
              ) : (
                <p className="muted">More claims or evidence will create better follow-up questions.</p>
              )}
            </div>
          </section>

          {topicRun ? (
            <section className="graph-notes" data-testid="topic-run-panel">
              <div>
                <h2>Topic Run</h2>
                <dl className="inspector-meta">
                  <div>
                    <dt>Status</dt>
                    <dd>{topicRun.status}</dd>
                  </div>
                  <div>
                    <dt>Claims</dt>
                    <dd>{topicRun.claimsCount}</dd>
                  </div>
                  <div>
                    <dt>Evidence</dt>
                    <dd>{topicRun.evidenceCount}</dd>
                  </div>
                  <div>
                    <dt>Graph</dt>
                    <dd>{topicRun.graphNodesCount} nodes / {topicRun.graphEdgesCount} edges</dd>
                  </div>
                </dl>
                {topicRun.queryPlan?.expandedQueries.length ? (
                  <ul className="reason-list">
                    {topicRun.queryPlan.expandedQueries.slice(0, 6).map((query) => (
                      <li key={query}>{query}</li>
                    ))}
                  </ul>
                ) : null}
              </div>
              <div>
                <h2>Report</h2>
                {topicReport ? <p>{topicReport.executiveSummary}</p> : null}
                {topicReport?.citations.length ? <p className="muted">{topicReport.citations.length} evidence citation(s)</p> : null}
                {topicReport?.evidenceGaps.length ? <p className="warning-text">{topicReport.evidenceGaps.length} visible evidence gap(s)</p> : null}
                {topicGraph ? <p className="muted">Topic graph contains {topicGraph.nodes.length} nodes and {topicGraph.edges.length} edges.</p> : null}
                <ul className="reason-list">
                  {Object.entries(topicRun.sourcePlan?.policyReasons ?? {})
                    .slice(0, 6)
                    .map(([sourceId, plan]) => (
                    <li key={sourceId}>
                      {plan.sourceName}: {plan.decision ?? "blocked"} / {plan.reason}
                    </li>
                  ))}
                </ul>
              </div>
            </section>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
