"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { PipelineProgress } from "@/components/progress/PipelineProgress";
import {
  analyzeTopicRun,
  askTopicGraphRag,
  getTopicRun,
  getTopicRunGraph,
  getTopicRunReport,
  getTopicRunStatus,
  startTopicRun
} from "@/lib/api/intelligence";
import { safeExternalUrl } from "@/lib/safe-url";
import type {
  IntelligenceReportItem,
  TopicGraphEdge,
  TopicGraphNode,
  TopicGraphView,
  TopicRunItem,
  TopicRunStatus,
  TopicRunStatusResponse
} from "@/types/intelligence";

const TERMINAL: ReadonlySet<TopicRunStatus> = new Set([
  "completed",
  "needs_review",
  "partial_success",
  "failed",
  "cancelled"
]);
const DETAIL_TABS = ["report", "graph", "qa"] as const;

function isCrawlReady(status: TopicRunStatusResponse) {
  return (
    status.status === "ingesting" &&
    status.stages.some(
      (entry) => entry.stage === "crawl" && entry.status === "succeeded"
    )
  );
}

const NODE_COLOR: Record<string, string> = {
  topic: "#2563eb",
  event: "#9333ea",
  claim: "#16a34a",
  evidence: "#0d9488",
  source: "#6b7280",
  entity: "#d97706",
  evidence_gap: "#ea580c",
  community_signal: "#dc2626"
};

const EDGE_STYLE: Record<string, { color: string; dash?: string }> = {
  claim_supported_by_evidence: { color: "#16a34a" },
  claim_contradicted_by_evidence: { color: "#dc2626", dash: "6 4" },
  claim_mentioned_by_evidence: { color: "#94a3b8", dash: "3 3" },
  evidence_from_source: { color: "#6b7280" },
  topic_has_event: { color: "#2563eb" },
  topic_has_claim: { color: "#2563eb" },
  event_has_claim: { color: "#9333ea" },
  event_involves_entity: { color: "#d97706" },
  claim_mentions_entity: { color: "#d97706", dash: "4 4" },
  claim_has_evidence_gap: { color: "#ea580c", dash: "5 5" }
};

function StatusBadge({ status }: { status: TopicRunStatus }) {
  const map: Record<string, string> = {
    completed: "badge status-completed",
    needs_review: "badge status-needs-review",
    partial_success: "badge status-partial",
    failed: "badge status-failed",
    cancelled: "badge status-cancelled"
  };
  const cls = map[status] ?? "badge status-running";
  return <span className={cls}>{status.replaceAll("_", " ")}</span>;
}

function ReportView({ report }: { report: IntelligenceReportItem }) {
  return (
    <div data-testid="topic-detail-report">
      <section className="card">
        <h2>Executive Summary</h2>
        <p>{report.executiveSummary || <span className="muted">No summary generated.</span>}</p>
      </section>

      <ReportSection title="Confirmed Findings" items={report.confirmedFindings} variant="confirmed">
        {(item) => <span>{(item.text as string) || JSON.stringify(item)}</span>}
      </ReportSection>

      <ReportSection title="Reported Claims" items={report.reportedClaims} variant="reported">
        {(item) => (
          <div>
            <div>{item.text as string}</div>
            {item.source ? <div className="muted small">via {item.source as string}</div> : null}
            {typeof (item.confidenceScore ?? item.confidence) === "number" ? (
              <div className="small">confidence {formatScore(item.confidenceScore ?? item.confidence)}%</div>
            ) : null}
          </div>
        )}
      </ReportSection>

      {report.communitySignals?.length ? (
        <section className="card" data-testid="report-community-signals">
          <h2>Community Signals</h2>
          <div className="warning-banner">
            ⚠ Community signals are NOT confirmed facts. They represent observed activity or discussion volume only.
          </div>
          <ul className="report-list">
            {report.communitySignals.map((s, i) => (
              <li key={i} className="card-row">
                <div>{(s.text as string) || JSON.stringify(s)}</div>
                {s.platform ? <div className="small muted">{s.platform as string}</div> : null}
                {s.note ? <div className="small warning-text">{s.note as string}</div> : null}
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <ReportSection title="Disputed / Unclear Points" items={report.disputedPoints} variant="disputed">
        {(item) => (
          <div>
            <strong>Claim:</strong> {String(item.text ?? item.claim ?? "")}
            {item.contradiction ? <div className="error-text small">↳ {item.contradiction as string}</div> : null}
          </div>
        )}
      </ReportSection>

      <ReportSection title="Evidence Gaps" items={report.evidenceGaps} variant="gap">
        {(item) => (
          <div>
            <div>{item.description as string}</div>
            <div className="small muted">
              {String(item.gapType ?? item.gap_type ?? "gap").replaceAll("_", " ")} · severity{" "}
              {(item.severity as string) ?? "unknown"}
            </div>
          </div>
        )}
      </ReportSection>

      {report.keyEntities?.length ? (
        <section className="card">
          <h2>Key Entities</h2>
          <div className="chip-row">
            {report.keyEntities.map((e, i) => (
              <span key={i} className="chip">
                {(e.name as string) ?? JSON.stringify(e)}
                {e.entityType ? <span className="muted small"> · {e.entityType as string}</span> : null}
              </span>
            ))}
          </div>
        </section>
      ) : null}

      <ScoreSeparator report={report} />

      {report.limitations?.length ? (
        <section className="card">
          <h2>Limitations</h2>
          <ul className="reason-list">
            {report.limitations.map((l, i) => (
              <li key={i}>{l}</li>
            ))}
          </ul>
        </section>
      ) : null}

      {report.citations?.length ? (
        <section className="card" data-testid="report-citations">
          <h2>Citations ({report.citations.length})</h2>
          <ol className="citation-list">
            {report.citations.map((c, i) => {
              const href = safeExternalUrl(c.url);
              return (
                <li key={(c.evidenceId as string) ?? i}>
                  <code className="small">{(c.evidenceId as string)?.slice(0, 8) ?? "?"}</code>
                  <span className="badge badge-support">{(c.supportType as string) ?? "support"}</span>
                  <span>{(c.sourceName as string) ?? (c.sourceId as string) ?? "source"}</span>
                  {href ? (
                    <a className="link-primary small" href={href} target="_blank" rel="noopener noreferrer">
                      open<span className="sr-only"> in a new tab</span>
                    </a>
                  ) : null}
                </li>
              );
            })}
          </ol>
        </section>
      ) : (
        <section className="card">
          <h2>Citations</h2>
          <p className="muted">No citations were produced for this run.</p>
        </section>
      )}
    </div>
  );
}

function formatScore(value: unknown) {
  if (typeof value !== "number") return 0;
  return Math.round(value <= 1 ? value * 100 : value);
}

function ReportSection({
  title,
  items,
  variant,
  children
}: {
  title: string;
  items: Array<Record<string, unknown>>;
  variant: string;
  children: (item: Record<string, unknown>) => React.ReactNode;
}) {
  if (!items?.length) {
    return (
      <section className="card">
        <h2>{title}</h2>
        <p className="muted">None.</p>
      </section>
    );
  }
  return (
    <section className="card" data-testid={`report-${variant}`}>
      <h2>
        {title} <span className="muted small">({items.length})</span>
      </h2>
      <ul className="report-list">
        {items.map((item, i) => (
          <li key={i} className="card-row">
            {children(item)}
          </li>
        ))}
      </ul>
    </section>
  );
}

function ScoreSeparator({ report }: { report: IntelligenceReportItem }) {
  const conf = report.confidenceSummary as Record<string, unknown> | undefined;
  const sig = report.signalSummary as Record<string, unknown> | undefined;
  if (!conf && !sig) return null;
  return (
    <section className="card">
      <h2>Confidence vs. Signal</h2>
      <p className="muted small">
        Confidence reflects evidence support. Signal reflects observable activity. They are separate scores.
      </p>
      <div className="metrics-row">
        {conf
          ? Object.entries(conf).map(([k, v]) => (
              <Metric key={`c-${k}`} label={`confidence · ${k}`} value={Number(v) || 0} />
            ))
          : null}
        {sig
          ? Object.entries(sig).map(([k, v]) => (
              <Metric key={`s-${k}`} label={`signal · ${k}`} value={Number(v) || 0} />
            ))
          : null}
      </div>
    </section>
  );
}

function Metric({ label, value }: { label: string; value: number }) {
  return (
    <div className="metric-tile">
      <div className="metric-value">{formatScore(value)}</div>
      <div className="metric-label">{label}</div>
    </div>
  );
}

function GraphView({ graph, onNodeClick }: { graph: TopicGraphView; onNodeClick: (n: TopicGraphNode) => void }) {
  const W = 880;
  const H = 540;
  const layout = useMemo(() => layoutGraph(graph.nodes, W, H), [graph.nodes]);
  const counts: Record<string, number> = {};
  for (const n of graph.nodes) counts[n.type] = (counts[n.type] ?? 0) + 1;

  return (
    <div className="card" data-testid="topic-detail-graph">
      <header className="graph-header">
        <h2>Evidence Graph</h2>
        <p className="muted small">
          {graph.nodes.length} nodes, {graph.edges.length} edges. Every node references a real DB record.
        </p>
      </header>
      <svg viewBox={`0 0 ${W} ${H}`} role="group" aria-label="Topic evidence graph">
        <title>Topic evidence graph with selectable nodes</title>
        <defs>
          <marker id="arrowhead2" markerHeight="6" markerWidth="6" orient="auto" refX="6" refY="3">
            <path d="M0,0 L0,6 L6,3 z" fill="#94a3b8" />
          </marker>
        </defs>
        {graph.edges.map((e) => {
          const a = layout.get(e.source);
          const b = layout.get(e.target);
          if (!a || !b) return null;
          const style = EDGE_STYLE[e.type] ?? { color: "#cbd5e1" };
          return (
            <line
              key={e.id}
              x1={a.x}
              y1={a.y}
              x2={b.x}
              y2={b.y}
              stroke={style.color}
              strokeWidth={1.2}
              strokeDasharray={style.dash}
              markerEnd="url(#arrowhead2)"
              opacity={0.8}
            />
          );
        })}
        {graph.nodes.map((n) => {
          const p = layout.get(n.id);
          if (!p) return null;
          const r = n.type === "topic" ? 18 : n.type === "event" ? 14 : 10;
          return (
            <g
              key={n.id}
              transform={`translate(${p.x},${p.y})`}
              onClick={() => onNodeClick(n)}
              onKeyDown={(event) => {
                if (event.key !== "Enter" && event.key !== " ") return;
                event.preventDefault();
                onNodeClick(n);
              }}
              style={{ cursor: "pointer" }}
              tabIndex={0}
              role="button"
              aria-label={`${n.type}: ${n.label}`}
            >
              <circle r={r} fill={NODE_COLOR[n.type] ?? "#94a3b8"} opacity={0.85} />
              {n.type === "evidence_gap" ? (
                <text textAnchor="middle" dy="0.35em" fontSize="10" fill="white">
                  !
                </text>
              ) : null}
              <text textAnchor="middle" dy={r + 11} fontSize="9" fill="#475569">
                {n.label.slice(0, 22)}
                {n.label.length > 22 ? "…" : ""}
              </text>
            </g>
          );
        })}
      </svg>
      <div className="legend-row small">
        {Object.entries(NODE_COLOR).map(([type, color]) => (
          <span key={type} className="legend-item">
            <span className="legend-dot" style={{ backgroundColor: color }} />
            {type.replaceAll("_", " ")} {counts[type] ? `(${counts[type]})` : ""}
          </span>
        ))}
      </div>
    </div>
  );
}

function layoutGraph(nodes: TopicGraphNode[], width: number, height: number) {
  // Lay out nodes in columns per type, vertically distributed.
  const positions = new Map<string, { x: number; y: number }>();
  const types: Record<string, TopicGraphNode[]> = {};
  for (const n of nodes) {
    types[n.type] = types[n.type] ?? [];
    types[n.type].push(n);
  }
  const order = ["topic", "event", "claim", "evidence", "source", "entity", "evidence_gap", "community_signal"];
  const present = order.filter((t) => types[t]?.length);
  present.forEach((type, ci) => {
    const list = types[type];
    const x = ((ci + 1) / (present.length + 1)) * width;
    list.forEach((n, ri) => {
      const y = list.length === 1 ? height / 2 : ((ri + 1) / (list.length + 1)) * height;
      positions.set(n.id, { x, y });
    });
  });
  return positions;
}

function GraphRagPanel({ topicRunId }: { topicRunId: string }) {
  const [question, setQuestion] = useState("What evidence is strongest, and what is still just a signal?");
  const [loading, setLoading] = useState(false);
  const [answer, setAnswer] = useState<{
    status: string;
    answer: string;
    citations: Array<Record<string, any>>;
    graphPaths: Array<Record<string, any>>;
    limitations: string[];
  } | null>(null);
  const [err, setErr] = useState<string | null>(null);

  async function ask(e: React.FormEvent) {
    e.preventDefault();
    const q = question.trim();
    if (!q) return;
    setLoading(true);
    setErr(null);
    setAnswer(null);
    try {
      const r = await askTopicGraphRag(topicRunId, q);
      setAnswer({
        status: r.status,
        answer: r.answer,
        citations: r.citations ?? [],
        graphPaths: r.graphPaths ?? [],
        limitations: r.limitations ?? []
      });
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="card graphrag-panel" data-testid="topic-detail-graphrag">
      <span className="eyebrow">Grounded Q&amp;A</span>
      <h2>Ask this evidence graph</h2>
      <p className="muted small">
        Answers are scoped to this run&rsquo;s evidence graph. The system returns &ldquo;insufficient evidence&rdquo; when graph paths
        cannot back the answer.
      </p>
      <form className="goal-command" onSubmit={ask}>
        <label>
          Question
          <input
            data-testid="topic-detail-graphrag-input"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask anything about this brief…"
          />
        </label>
        <button data-testid="topic-detail-graphrag-ask" type="submit" disabled={loading || !question.trim()}>
          {loading ? "Thinking…" : "Ask"}
        </button>
      </form>

      {err ? <ErrorState message={err} /> : null}

      {answer ? (
        <div data-testid="topic-detail-graphrag-answer">
          {answer.status === "insufficient_evidence" ? (
            <div className="warning-banner">⚠ Insufficient evidence — the system declined to answer with citations.</div>
          ) : null}
          <p>{answer.answer}</p>
          {answer.citations.length ? (
            <section>
              <h3 className="small">Citations ({answer.citations.length})</h3>
              <ol className="citation-list">
                {answer.citations.map((c, i) => {
                  const href = safeExternalUrl(c.url);
                  return (
                    <li key={i}>
                      <code className="small">{(c.evidenceId as string)?.slice(0, 8) ?? "?"}</code>
                      <span className="badge badge-support">{(c.supportType as string) ?? "support"}</span>
                      <span>{(c.sourceName as string) ?? (c.sourceId as string) ?? "source"}</span>
                      {href ? (
                        <a className="link-primary small" href={href} target="_blank" rel="noopener noreferrer">
                          open<span className="sr-only"> in a new tab</span>
                        </a>
                      ) : null}
                    </li>
                  );
                })}
              </ol>
            </section>
          ) : (
            <p className="muted small">No citations attached.</p>
          )}
          {answer.limitations.length ? (
            <ul className="reason-list small">
              {answer.limitations.map((l, i) => (
                <li key={i}>{l}</li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}

export default function TopicRunDetailPage() {
  const { id } = useParams() as { id: string };
  const searchParams = useSearchParams();
  const autostart = searchParams?.get("autostart") === "1";

  const [status, setStatus] = useState<TopicRunStatusResponse | null>(null);
  const [topicRun, setTopicRun] = useState<TopicRunItem | null>(null);
  const [report, setReport] = useState<IntelligenceReportItem | null>(null);
  const [graph, setGraph] = useState<TopicGraphView | null>(null);
  const [reportUnavailable, setReportUnavailable] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedNode, setSelectedNode] = useState<TopicGraphNode | null>(null);
  const [activeTab, setActiveTab] = useState<"report" | "graph" | "qa">("report");
  const [analysisStarting, setAnalysisStarting] = useState(false);
  const [analysisStarted, setAnalysisStarted] = useState(false);
  const [reloadGeneration, setReloadGeneration] = useState(0);
  const startCalled = useRef(false);

  // Polling status until terminal.
  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | null = null;
    const tick = async () => {
      if (cancelled) return;
      try {
        const s = await getTopicRunStatus(id);
        if (cancelled) return;
        setStatus(s);
        const crawlReady = isCrawlReady(s);
        if (!TERMINAL.has(s.status) && (!crawlReady || analysisStarted)) {
          timer = setTimeout(tick, 1500);
        } else if (
          TERMINAL.has(s.status) &&
          s.status !== "failed" &&
          s.status !== "cancelled"
        ) {
          // Fetch terminal artefacts (report + graph).
          getTopicRunReport(id)
            .then((r) => !cancelled && setReport(r.report))
            .catch(() => !cancelled && setReportUnavailable(true));
          getTopicRunGraph(id).then((r) => !cancelled && setGraph(r.graph)).catch(() => {});
        }
      } catch (e) {
        if (!cancelled) {
          setError(e instanceof Error ? e.message : String(e));
        }
      }
    };
    tick();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [analysisStarted, id, reloadGeneration]);

  useEffect(() => {
    let cancelled = false;
    getTopicRun(id)
      .then((response) => {
        if (!cancelled) setTopicRun(response.topicRun);
      })
      .catch(() => {
        // Status polling remains authoritative; timing is a display enhancement.
      });
    return () => {
      cancelled = true;
    };
  }, [id, reloadGeneration, status?.status]);

  // Auto-start when ?autostart=1 was passed and run is still pending.
  useEffect(() => {
    if (!autostart || startCalled.current || !status) return;
    if (status.status !== "pending") return;
    startCalled.current = true;
    startTopicRun(id).catch((e) => setError(e instanceof Error ? e.message : String(e)));
  }, [autostart, status, id]);

  async function beginAnalysis() {
    setError(null);
    setAnalysisStarting(true);
    try {
      await analyzeTopicRun(id);
      setAnalysisStarted(true);
    } catch (reason) {
      setAnalysisStarted(false);
      setError(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setAnalysisStarting(false);
    }
  }

  function retryStatus() {
    setError(null);
    setStatus(null);
    setTopicRun(null);
    setReport(null);
    setGraph(null);
    setReportUnavailable(false);
    setReloadGeneration((value) => value + 1);
  }

  function handleTabKeyDown(event: React.KeyboardEvent<HTMLButtonElement>) {
    if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
    event.preventDefault();
    const currentIndex = DETAIL_TABS.indexOf(activeTab);
    const nextIndex =
      event.key === "Home"
        ? 0
        : event.key === "End"
          ? DETAIL_TABS.length - 1
          : event.key === "ArrowRight"
            ? (currentIndex + 1) % DETAIL_TABS.length
            : (currentIndex - 1 + DETAIL_TABS.length) % DETAIL_TABS.length;
    const nextTab = DETAIL_TABS[nextIndex];
    setActiveTab(nextTab);
    document.getElementById(`detail-tab-${nextTab}`)?.focus();
  }

  if (error) {
    return (
      <div className="page-stack">
        <Link href="/topic-runs" className="link-primary small">
          ← Back to runs
        </Link>
        <ErrorState message={error} onRetry={retryStatus} />
      </div>
    );
  }

  if (!status) return <LoadingState message="Loading topic run…" />;

  const crawlReady = isCrawlReady(status);
  const restartInterrupted = status.errors.some((message) =>
    message.toLocaleLowerCase().includes("pipeline was interrupted by a backend restart")
  );

  return (
    <div className="page-stack">
      <section className="topic-detail-header">
        <div>
          <Link href="/topic-runs" className="link-primary small">
            ← History
          </Link>
          <h1>{report?.title ?? "Topic Run"}</h1>
          <p>Trace the brief back through its claims, evidence, relationships, and sources.</p>
        </div>
        <StatusBadge status={status.status} />
      </section>

      <PipelineProgress
        active={!TERMINAL.has(status.status) && !crawlReady}
        complete={
          (TERMINAL.has(status.status) &&
            status.status !== "failed" &&
            status.status !== "cancelled") ||
          crawlReady
        }
        failed={status.status === "failed"}
        cancelled={status.status === "cancelled"}
        counts={status.counts}
        phase={crawlReady ? "crawl" : "full"}
        progress={status.progress}
        stages={status.stages}
        startedAt={topicRun?.startedAt}
        finishedAt={topicRun?.finishedAt}
        interrupted={restartInterrupted}
      />

      {status.warnings.length || status.errors.length ? (
        <section className="run-notices" aria-label="Run notices">
          {status.warnings.map((warning, index) => <p className="warning-text" key={`warning-${index}`}>{warning}</p>)}
          {status.errors.map((message, index) => <p className="error-text" key={`error-${index}`}>{message}</p>)}
        </section>
      ) : null}

      {status.status === "cancelled" ? (
        <section className="state state-cancelled">
          <h2>This run was cancelled</h2>
          <p>Completed collection work remains recorded, but no new analysis will continue for this run.</p>
          <Link className="primary-button" href="/workspace">Start a new analysis</Link>
        </section>
      ) : status.status === "failed" ? (
        <section className="state state-error">
          <h2>This run stopped before a report was produced</h2>
          <p>Review the notice above, then start a new analysis after correcting the configuration or source issue.</p>
          <Link className="primary-button" href="/workspace">Start a new analysis</Link>
        </section>
      ) : crawlReady ? (
        <section className="analysis-next-step">
          <div>
            <strong>{status.counts.rawItems ? "The collection is ready." : "No sources were collected."}</strong>
            <span>
              {status.counts.rawItems
                ? "Continue with claim extraction, evidence scoring, graph construction, and the cited brief."
                : "Enable real ingestion or broaden the source choices, then start a new analysis."}
            </span>
          </div>
          {status.counts.rawItems ? (
            <button className="primary-button" disabled={analysisStarting} onClick={() => void beginAnalysis()} type="button">
              {analysisStarting ? "Starting analysis…" : "Analyze collection"}
            </button>
          ) : (
            <Link className="primary-button" href="/workspace">Start again</Link>
          )}
        </section>
      ) : TERMINAL.has(status.status) ? (
        <>
          <nav className="tab-row" role="tablist" aria-label="Topic run sections">
            <button
              aria-controls="detail-panel-report"
              role="tab"
              data-testid="tab-report"
              aria-selected={activeTab === "report"}
              className={`tab ${activeTab === "report" ? "tab-active" : ""}`}
              id="detail-tab-report"
              onClick={() => setActiveTab("report")}
              onKeyDown={handleTabKeyDown}
              tabIndex={activeTab === "report" ? 0 : -1}
              type="button"
            >
              Brief
            </button>
            <button
              aria-controls="detail-panel-graph"
              role="tab"
              data-testid="tab-graph"
              aria-selected={activeTab === "graph"}
              className={`tab ${activeTab === "graph" ? "tab-active" : ""}`}
              id="detail-tab-graph"
              onClick={() => setActiveTab("graph")}
              onKeyDown={handleTabKeyDown}
              tabIndex={activeTab === "graph" ? 0 : -1}
              type="button"
            >
              Evidence Graph
            </button>
            <button
              aria-controls="detail-panel-qa"
              role="tab"
              data-testid="tab-qa"
              aria-selected={activeTab === "qa"}
              className={`tab ${activeTab === "qa" ? "tab-active" : ""}`}
              id="detail-tab-qa"
              onClick={() => setActiveTab("qa")}
              onKeyDown={handleTabKeyDown}
              tabIndex={activeTab === "qa" ? 0 : -1}
              type="button"
            >
              GraphRAG Q&amp;A
            </button>
          </nav>

          {activeTab === "report" ? (
            <div
              aria-labelledby="detail-tab-report"
              id="detail-panel-report"
              role="tabpanel"
              tabIndex={0}
            >
              {report ? (
                <ReportView report={report} />
              ) : reportUnavailable ? (
                <EmptyState message="No report was produced for this run." />
              ) : (
                <LoadingState message="Loading report…" />
              )}
            </div>
          ) : null}

          {activeTab === "graph" ? (
            <div
              aria-labelledby="detail-tab-graph"
              id="detail-panel-graph"
              role="tabpanel"
              tabIndex={0}
            >
              {graph ? (
                <>
                  <GraphView graph={graph} onNodeClick={setSelectedNode} />
                  {selectedNode ? (
                    <section className="card" data-testid="graph-node-detail" aria-live="polite">
                      <h3>
                        Selected · {selectedNode.type}
                      </h3>
                      <p>{selectedNode.label}</p>
                      <dl className="inspector-meta small">
                        <div>
                          <dt>Type</dt>
                          <dd>{selectedNode.type}</dd>
                        </div>
                        <div>
                          <dt>DB record</dt>
                          <dd>
                            <code>{(selectedNode.ref_id ?? selectedNode.id).slice(0, 12)}</code>
                          </dd>
                        </div>
                        {typeof selectedNode.confidence_score === "number" ? (
                          <div>
                            <dt>Confidence</dt>
                            <dd>{formatScore(selectedNode.confidence_score)}%</dd>
                          </div>
                        ) : null}
                        {typeof selectedNode.signal_score === "number" ? (
                          <div>
                            <dt>Signal</dt>
                            <dd>{formatScore(selectedNode.signal_score)}%</dd>
                          </div>
                        ) : null}
                        {selectedNode.status ? (
                          <div>
                            <dt>Status</dt>
                            <dd>{selectedNode.status}</dd>
                          </div>
                        ) : null}
                      </dl>
                    </section>
                  ) : (
                    <EmptyState message="Select a node to inspect." />
                  )}
                </>
              ) : (
                <EmptyState message="Graph was not built for this run." />
              )}
            </div>
          ) : null}

          {activeTab === "qa" ? (
            <div
              aria-labelledby="detail-tab-qa"
              id="detail-panel-qa"
              role="tabpanel"
              tabIndex={0}
            >
              <GraphRagPanel topicRunId={id} />
            </div>
          ) : null}
        </>
      ) : (
        <EmptyState message="Pipeline still running. The report and graph will appear when it finishes." />
      )}
    </div>
  );
}
