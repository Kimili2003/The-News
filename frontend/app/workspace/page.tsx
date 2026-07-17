"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ErrorState } from "@/components/common/ErrorState";
import { ForceGraph } from "@/components/workspace/ForceGraph";
import { InsightsDashboard } from "@/components/workspace/InsightsDashboard";
import { SettingsPanel } from "@/components/workspace/SettingsPanel";
import {
  askTopicGraphRag,
  createTopicRunOnly,
  getTopicRunGraph,
  getTopicRunReport,
  listDiscoveryCategories,
  saveTopicRun
} from "@/lib/api/intelligence";
import type {
  IntelligenceReportItem,
  TopicGraphNode,
  TopicGraphView,
  TopicRunStatus
} from "@/types/intelligence";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "";
const STORAGE_KEY = "evidence-intel-llm-config";

type LiveStage = {
  stage: string;
  status: string;
  message?: string | null;
  details?: Record<string, any> | null;
  at?: string | null;
};

type LiveCounts = {
  rawItems: number;
  claims: number;
  evidence: number;
  events: number;
  graphNodes: number;
  graphEdges: number;
};

type EvidenceRole = {
  code: string;
  label: string;
  tone: "green" | "blue" | "amber" | "red" | "violet" | "slate";
  canConfirmFacts: boolean;
  requiresCorroboration: boolean;
  hint: string;
};

type LiveRawItem = {
  id: string;
  title: string;
  url: string;
  snippet: string;
  sourceType: string;
  sourceName?: string | null;
  publishedAt?: string | null;
  discoveryQuery?: string | null;
  evidenceRole?: EvidenceRole | null;
  discoveryCategory?: string | null;
  publisher?: string | null;
};

const ROLE_ORDER = [
  "primary_confirms",
  "engineering_activity",
  "reports_event",
  "encyclopedic",
  "community_signal",
  "unverified_context",
  "unknown",
] as const;

const ROLE_DEFAULT_LABEL: Record<string, string> = {
  primary_confirms: "Primary confirms",
  engineering_activity: "Engineering activity",
  reports_event: "Reports event",
  encyclopedic: "Encyclopedic context",
  community_signal: "Community signal",
  unverified_context: "Unverified",
  unknown: "Unknown"
};

type WorkflowStage = "idle" | "crawling" | "crawl_done" | "analyzing" | "complete" | "failed";

const STAGE_LABELS: Record<string, string> = {
  planning: "Planning queries",
  source_planning: "Selecting sources",
  ingestion: "Crawling sources",
  crawl: "Crawl complete",
  auto_review: "Auto-reviewing trusted sources",
  candidate_event_seed: "Seeding candidate events",
  extraction: "Extracting claims",
  auto_approve_review: "Approving review items",
  scoring: "Scoring evidence",
  clustering: "Clustering events",
  graph: "Building evidence graph",
  graph_build: "Building evidence graph",
  report: "Generating report",
  evaluation: "Running evaluation",
  completed: "Completed"
};

const TERMINAL: ReadonlySet<TopicRunStatus> = new Set(["completed", "needs_review", "partial_success", "failed"]);

export default function WorkspacePage() {
  const [topic, setTopic] = useState("具身智能");
  const [argument, setArgument] = useState("");
  const [runId, setRunId] = useState<string | null>(null);
  const [stage, setStage] = useState<WorkflowStage>("idle");
  const [stages, setStages] = useState<LiveStage[]>([]);
  const [rawItems, setRawItems] = useState<LiveRawItem[]>([]);
  const [counts, setCounts] = useState<LiveCounts>({ rawItems: 0, claims: 0, evidence: 0, events: 0, graphNodes: 0, graphEdges: 0 });
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<IntelligenceReportItem | null>(null);
  const [graph, setGraph] = useState<TopicGraphView | null>(null);
  const [selectedNode, setSelectedNode] = useState<TopicGraphNode | null>(null);
  const [showSettings, setShowSettings] = useState(false);
  const [question, setQuestion] = useState("");
  const [qaLoading, setQaLoading] = useState(false);
  const [qaResult, setQaResult] = useState<{ answer: string; citations: any[]; status: string; limitations: string[] } | null>(null);
  const [categories, setCategories] = useState<Array<{ key: string; label: string; sourceType: string; canConfirmFacts: boolean }>>([]);
  const [chosenCategories, setChosenCategories] = useState<Set<string>>(new Set(["news", "encyclopedia", "academic", "hackernews"]));
  const [activeRoleFilter, setActiveRoleFilter] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const sseRef = useRef<EventSource | null>(null);

  useEffect(() => {
    listDiscoveryCategories().then((r) => setCategories(r.items)).catch(() => {});
  }, []);

  const examples = useMemo(
    () => ["具身智能", "NVIDIA", "加拿大移民政策", "humanoid robots"],
    []
  );

  const cleanup = useCallback(() => {
    if (sseRef.current) {
      sseRef.current.close();
      sseRef.current = null;
    }
  }, []);

  useEffect(() => cleanup, [cleanup]);

  function readActiveProvider(): "heuristic" | "anthropic" | "openai" {
    try {
      const stored = localStorage.getItem(STORAGE_KEY);
      if (stored) {
        const c = JSON.parse(stored);
        return c.provider ?? "heuristic";
      }
    } catch {}
    return "heuristic";
  }

  function openSse(id: string, phase: "crawl" | "analyze", onTerminal: () => void) {
    cleanup();
    const es = new EventSource(`${API_BASE}/api/topic-runs/${id}/stream?phase=${phase}`);
    sseRef.current = es;
    es.addEventListener("stage", (ev) => {
      try {
        setStages((prev) => [...prev, JSON.parse((ev as MessageEvent).data)]);
      } catch {}
    });
    es.addEventListener("counts", (ev) => {
      try {
        setCounts(JSON.parse((ev as MessageEvent).data));
      } catch {}
    });
    es.addEventListener("raw_item", (ev) => {
      try {
        const item = JSON.parse((ev as MessageEvent).data);
        setRawItems((prev) => [...prev, item]);
      } catch {}
    });
    es.addEventListener("terminal", (ev) => {
      try {
        const data = JSON.parse((ev as MessageEvent).data);
        if (data.errorMessage) setError(data.errorMessage);
      } catch {}
      es.close();
      sseRef.current = null;
      onTerminal();
    });
    es.onerror = () => {
      es.close();
      sseRef.current = null;
    };
  }

  async function startCrawl() {
    const t = topic.trim();
    if (!t) return;
    cleanup();
    setError(null);
    setStages([]);
    setRawItems([]);
    setCounts({ rawItems: 0, claims: 0, evidence: 0, events: 0, graphNodes: 0, graphEdges: 0 });
    setReport(null);
    setGraph(null);
    setSelectedNode(null);
    setQaResult(null);

    const queryTopic = argument.trim() ? `${t} — ${argument.trim()}` : t;
    setStage("crawling");
    setSaved(false);
    let id: string;
    try {
      const cats = Array.from(chosenCategories);
      const created = await createTopicRunOnly(queryTopic, cats);
      id = created.topicRun.id;
      setRunId(id);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setStage("failed");
      return;
    }

    openSse(id, "crawl", () => setStage("crawl_done"));
  }

  function startAnalysis() {
    if (!runId) return;
    const active = readActiveProvider();
    if (active === "heuristic") {
      // Heuristic still works, just warn once.
      const proceed = confirm(
        "No LLM API key configured. The heuristic fallback will produce conservative quote-only extraction.\n\n" +
        "Continue with heuristic, or click ⚙ LLM Provider first to configure Claude / OpenAI."
      );
      if (!proceed) {
        setShowSettings(true);
        return;
      }
    }
    setError(null);
    setStage("analyzing");
    openSse(runId, "analyze", async () => {
      try {
        const [r, g] = await Promise.all([getTopicRunReport(runId), getTopicRunGraph(runId)]);
        setReport(r.report);
        setGraph(g.graph);
        setStage("complete");
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e));
        setStage("failed");
      }
    });
  }

  function reset() {
    cleanup();
    setRunId(null);
    setStage("idle");
    setStages([]);
    setRawItems([]);
    setCounts({ rawItems: 0, claims: 0, evidence: 0, events: 0, graphNodes: 0, graphEdges: 0 });
    setReport(null);
    setGraph(null);
    setSelectedNode(null);
    setQaResult(null);
    setError(null);
  }

  async function ask() {
    if (!runId) return;
    const q = question.trim();
    if (!q) return;
    setQaLoading(true);
    setQaResult(null);
    try {
      const r = await askTopicGraphRag(runId, q);
      setQaResult({
        answer: r.answer,
        citations: r.citations ?? [],
        status: r.status,
        limitations: r.limitations ?? []
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setQaLoading(false);
    }
  }

  const inputDisabled = stage !== "idle" && stage !== "failed";

  return (
    <div className="workspace">
      <SettingsPanel open={showSettings} onClose={() => setShowSettings(false)} />

      <header className="workspace-header">
        <div>
          <h1>Evidence Intelligence Workspace</h1>
          <p>
            <strong>Step 1 · Crawl.</strong> Enter a topic. The system crawls arXiv, RSS, HN, GitHub releases in real time.
            <br />
            <strong>Step 2 · Analyze.</strong> Review the items you crawled, then trigger LLM extraction and an interactive evidence graph.
          </p>
        </div>
        <button data-testid="open-settings" className="ghost-button" onClick={() => setShowSettings(true)}>
          ⚙ LLM Provider
        </button>
      </header>

      <section className="workspace-input">
        <label>
          <span className="field-label">Topic</span>
          <input
            data-testid="workspace-topic"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            placeholder="e.g. 具身智能, embodied AI, AI export controls"
            disabled={inputDisabled}
          />
        </label>
        <label>
          <span className="field-label">Argument or angle (optional)</span>
          <input
            data-testid="workspace-argument"
            value={argument}
            onChange={(e) => setArgument(e.target.value)}
            placeholder='e.g. "scaling laws are losing relevance"'
            disabled={inputDisabled}
          />
        </label>
        {stage === "idle" || stage === "failed" ? (
          <button data-testid="workspace-start" className="primary-button" onClick={startCrawl} disabled={!topic.trim() || chosenCategories.size === 0}>
            Start crawl →
          </button>
        ) : (
          <button data-testid="workspace-reset" className="ghost-button" onClick={reset}>
            New run
          </button>
        )}
        {categories.length > 0 ? (
          <fieldset className="category-picker" data-testid="workspace-categories">
            <legend className="field-label">Crawl from</legend>
            {categories.map((c) => (
              <label key={c.key} className={`category-chip ${chosenCategories.has(c.key) ? "on" : ""}`}>
                <input
                  type="checkbox"
                  checked={chosenCategories.has(c.key)}
                  disabled={inputDisabled}
                  onChange={() =>
                    setChosenCategories((prev) => {
                      const next = new Set(prev);
                      if (next.has(c.key)) next.delete(c.key); else next.add(c.key);
                      return next;
                    })
                  }
                />
                <span>{c.label}</span>
                {!c.canConfirmFacts ? <span className="muted small"> · signal-only</span> : null}
              </label>
            ))}
          </fieldset>
        ) : null}
        {stage === "idle" ? (
          <div className="example-row">
            {examples.map((ex) => (
              <button
                key={ex}
                className="example-chip"
                onClick={() => {
                  setTopic(ex);
                  setArgument("");
                }}
              >
                {ex}
              </button>
            ))}
          </div>
        ) : null}
      </section>

      {error ? <ErrorState message={error} /> : null}

      {/* Live insights dashboard — updates as raw items stream in */}
      {rawItems.length > 0 ? <InsightsDashboard items={rawItems} /> : null}

      {/* Stage 1: Live crawl */}
      {stage !== "idle" ? (
        <section className="card" data-testid="workspace-crawl-section">
          <header className="live-header">
            <h2>
              {stage === "crawling" ? "1 · Crawling live…" : "1 · Crawled items"}
              {stage === "crawling" ? <span className="pulse-dot" /> : null}
            </h2>
            <span className="muted small">{rawItems.length} item(s) from real sources</span>
          </header>

          {rawItems.length ? (
            <RoleGroupedItems
              items={rawItems}
              activeRole={activeRoleFilter}
              onRoleSelect={setActiveRoleFilter}
            />
          ) : (
            <p className="muted small">{stage === "crawling" ? "Waiting for the first item…" : "No items crawled."}</p>
          )}

          {stage === "crawl_done" || stage === "analyzing" || stage === "complete" ? (
            <div className="post-crawl-actions">
              <p className="muted small">
                Review the items above. Click <strong>Start analysis</strong> to extract claims, link evidence, build the graph,
                and generate a cited report.
              </p>
              {stage === "crawl_done" ? (
                <button
                  data-testid="workspace-analyze"
                  className="primary-button"
                  onClick={startAnalysis}
                  disabled={rawItems.length === 0}
                >
                  Start analysis →
                </button>
              ) : (
                <span className="muted small">Analysis stage active.</span>
              )}
            </div>
          ) : null}
        </section>
      ) : null}

      {/* Stage 2: Analysis progress */}
      {stage === "analyzing" || stage === "complete" ? (
        <section className="card" data-testid="workspace-analyze-section">
          <header className="live-header">
            <h2>
              {stage === "analyzing" ? "2 · Analyzing live…" : "2 · Analysis complete"}
              {stage === "analyzing" ? <span className="pulse-dot" /> : null}
            </h2>
          </header>
          <div className="metrics-row">
            <Metric label="Claims" value={counts.claims} live={stage === "analyzing"} />
            <Metric label="Evidence" value={counts.evidence} live={stage === "analyzing"} />
            <Metric label="Events" value={counts.events} live={stage === "analyzing"} />
            <Metric label="Graph nodes" value={counts.graphNodes} live={stage === "analyzing"} />
            <Metric label="Graph edges" value={counts.graphEdges} live={stage === "analyzing"} />
          </div>
          <StageList stages={stages.filter((s) => !["planning", "source_planning", "ingestion", "crawl"].includes(s.stage))} />
        </section>
      ) : null}

      {/* Stage 3: Report */}
      {stage === "complete" && report ? (
        <section className="card" data-testid="workspace-report">
          <header className="live-header">
            <h2>3 · Intelligence brief</h2>
            <div style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
              <span className="muted small">{report.citations.length} citation(s)</span>
              {runId && !saved ? (
                <button
                  className="primary-button"
                  data-testid="workspace-save"
                  onClick={async () => {
                    setSaving(true);
                    try {
                      await saveTopicRun(runId);
                      setSaved(true);
                    } catch (e) {
                      setError(e instanceof Error ? e.message : String(e));
                    } finally {
                      setSaving(false);
                    }
                  }}
                  disabled={saving}
                >
                  {saving ? "Saving…" : "💾 Save this run"}
                </button>
              ) : null}
              {saved ? <span className="badge status-completed">Saved</span> : null}
            </div>
          </header>
          <p>{report.executiveSummary || <span className="muted">No summary generated.</span>}</p>
          <div className="report-grid">
            <ReportColumn title="Reported claims" testid="report-reported" items={report.reportedClaims} render={(c) => (
              <div><div>{c.text as string}</div>{c.source ? <div className="muted small">via {c.source as string}</div> : null}</div>
            )}/>
            <ReportColumn title="Community signals" testid="report-community" items={report.communitySignals}
              warning="Community signals are NOT confirmed facts."
              render={(s) => <div>{(s.text as string) || JSON.stringify(s)}</div>}/>
            <ReportColumn title="Disputed" testid="report-disputed" items={report.disputedPoints} render={(d) => (
              <div><strong>{d.claim as string}</strong>{d.contradiction ? <div className="error-text small">↳ {d.contradiction as string}</div> : null}</div>
            )}/>
            <ReportColumn title="Evidence gaps" testid="report-gaps" items={report.evidenceGaps}
              warning={`${report.evidenceGaps.length} gap(s)`}
              render={(g) => (
                <div>
                  <div>{g.description as string}</div>
                  <div className="muted small">{(g.gap_type as string) ?? "gap"} · {(g.severity as string) ?? "—"}</div>
                </div>
              )}/>
          </div>
          {report.citations.length ? (
            <details>
              <summary>Citations ({report.citations.length})</summary>
              <ol className="citation-list">
                {report.citations.slice(0, 30).map((c, i) => (
                  <li key={(c.evidenceId as string) ?? i}>
                    <code className="small">{(c.evidenceId as string)?.slice(0, 8) ?? "?"}</code>
                    <span className="badge badge-support">{(c.supportType as string) ?? "support"}</span>
                    <span>{(c.sourceName as string) ?? "source"}</span>
                    {c.url ? <a className="link-primary small" href={c.url as string} target="_blank" rel="noreferrer">open</a> : null}
                  </li>
                ))}
              </ol>
            </details>
          ) : null}
        </section>
      ) : null}

      {/* Stage 4: Interactive graph */}
      {stage === "complete" && graph ? (
        <section className="card" data-testid="workspace-graph">
          <header className="live-header">
            <h2>4 · Interactive evidence graph</h2>
            <span className="muted small">{graph.nodes.length} nodes · {graph.edges.length} edges</span>
          </header>
          <ForceGraph graph={graph} onNodeClick={setSelectedNode} />
          {selectedNode ? (
            <div className="node-detail" data-testid="workspace-node-detail">
              <strong>{selectedNode.type}</strong>: {selectedNode.label}
              <div className="muted small">
                ref_id: <code>{(selectedNode.ref_id ?? selectedNode.id).slice(0, 12)}</code>
              </div>
            </div>
          ) : (
            <p className="muted small">Click a node to inspect.</p>
          )}
        </section>
      ) : null}

      {/* Stage 5: GraphRAG */}
      {stage === "complete" && runId ? (
        <section className="card" data-testid="workspace-qa">
          <header className="live-header">
            <h2>5 · GraphRAG Q&amp;A</h2>
            <span className="muted small">Answers grounded in the evidence graph above.</span>
          </header>
          <form className="qa-form" onSubmit={(e) => { e.preventDefault(); ask(); }}>
            <input
              data-testid="workspace-qa-input"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="What is the strongest evidence? Where are the disputes? What is missing?"
            />
            <button data-testid="workspace-qa-ask" className="primary-button" type="submit" disabled={qaLoading || !question.trim()}>
              {qaLoading ? "Thinking…" : "Ask"}
            </button>
          </form>
          {qaResult ? (
            <div className="qa-result" data-testid="workspace-qa-result">
              {qaResult.status === "insufficient_evidence" ? (
                <div className="warning-banner">⚠ Insufficient evidence — declined to answer without citations.</div>
              ) : null}
              <p>{qaResult.answer}</p>
              {qaResult.citations.length ? (
                <ol className="citation-list">
                  {qaResult.citations.slice(0, 20).map((c, i) => (
                    <li key={i}>
                      <code className="small">{(c.evidenceId as string)?.slice(0, 8) ?? "?"}</code>
                      <span className="badge badge-support">{(c.supportType as string) ?? "support"}</span>
                      <span>{(c.sourceName as string) ?? "source"}</span>
                      {c.url ? <a className="link-primary small" href={c.url as string} target="_blank" rel="noreferrer">open</a> : null}
                    </li>
                  ))}
                </ol>
              ) : null}
              {qaResult.limitations.length ? (
                <ul className="reason-list small">{qaResult.limitations.map((l, i) => <li key={i}>{l}</li>)}</ul>
              ) : null}
            </div>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}

function Metric({ label, value, live }: { label: string; value: number; live: boolean }) {
  return (
    <div className={`metric-tile ${live ? "metric-live" : ""}`}>
      <div className="metric-value">{value}</div>
      <div className="metric-label">{label}</div>
    </div>
  );
}

function StageList({ stages }: { stages: LiveStage[] }) {
  if (!stages.length) return <p className="muted small">Waiting for stage updates…</p>;
  return (
    <ol className="stage-list" data-testid="workspace-stages">
      {stages.slice(-20).map((s, i) => {
        const label = STAGE_LABELS[s.stage] ?? s.stage.replaceAll("_", " ");
        const ok = s.status === "succeeded";
        const failed = s.status === "failed";
        const skipped = s.status === "skipped";
        return (
          <li key={`${s.stage}-${s.at}-${i}`} className={`stage-row ${ok ? "ok" : skipped ? "skip" : failed ? "fail" : "run"}`}>
            <span className="stage-dot" />
            <span className="stage-label">{label}</span>
            <span className="stage-status small">{s.status}</span>
            {s.message ? <span className="muted small">{s.message}</span> : null}
          </li>
        );
      })}
    </ol>
  );
}

function RoleGroupedItems({
  items,
  activeRole,
  onRoleSelect
}: {
  items: LiveRawItem[];
  activeRole: string | null;
  onRoleSelect: (code: string | null) => void;
}) {
  // Group by role code, preserving stable display order.
  const groups: Record<string, LiveRawItem[]> = {};
  for (const it of items) {
    const code = it.evidenceRole?.code ?? "unknown";
    (groups[code] = groups[code] ?? []).push(it);
  }
  const presentRoles = ROLE_ORDER.filter((r) => groups[r]?.length);
  const otherRoles = Object.keys(groups).filter((r) => !ROLE_ORDER.includes(r as any));
  const orderedRoles = [...presentRoles, ...otherRoles];

  // Summary chips at the top — clickable filter.
  return (
    <div data-testid="workspace-raw-items">
      <div className="role-summary" data-testid="role-summary">
        <button
          className={`role-chip ${activeRole === null ? "on" : ""}`}
          onClick={() => onRoleSelect(null)}
        >
          All <span className="muted small">({items.length})</span>
        </button>
        {orderedRoles.map((code) => {
          const sample = groups[code][0]?.evidenceRole;
          const tone = sample?.tone ?? "slate";
          const label = sample?.label ?? ROLE_DEFAULT_LABEL[code] ?? code;
          return (
            <button
              key={code}
              className={`role-chip role-tone-${tone} ${activeRole === code ? "on" : ""}`}
              data-testid={`role-chip-${code}`}
              onClick={() => onRoleSelect(activeRole === code ? null : code)}
            >
              {label} <span className="muted small">({groups[code].length})</span>
            </button>
          );
        })}
      </div>

      {orderedRoles
        .filter((code) => activeRole === null || activeRole === code)
        .map((code) => (
          <RoleSection
            key={code}
            code={code}
            items={groups[code]}
          />
        ))}
    </div>
  );
}

function RoleSection({ code, items }: { code: string; items: LiveRawItem[] }) {
  const sample = items[0]?.evidenceRole;
  const tone = sample?.tone ?? "slate";
  const label = sample?.label ?? ROLE_DEFAULT_LABEL[code] ?? code;
  const hint = sample?.hint;
  return (
    <section className={`role-section role-tone-${tone}`} data-testid={`role-section-${code}`}>
      <header className="role-section-header">
        <h3>
          <span className={`role-dot role-dot-${tone}`} aria-hidden="true" />
          {label} <span className="muted small">· {items.length}</span>
        </h3>
        {hint ? <p className="muted small role-hint">{hint}</p> : null}
      </header>
      <ul className="raw-grid">
        {items.map((r) => (
          <RawItemCard key={r.id} item={r} />
        ))}
      </ul>
    </section>
  );
}

function RawItemCard({ item }: { item: LiveRawItem }) {
  const role = item.evidenceRole;
  const tone = role?.tone ?? "slate";
  return (
    <li className={`raw-card role-tone-${tone}`} data-testid="raw-card">
      <div className="raw-card-meta">
        {role ? (
          <span
            className={`role-pill role-tone-${tone}`}
            title={role.hint}
            data-testid={`role-pill-${role.code}`}
          >
            {role.label}
          </span>
        ) : null}
        <span className="badge badge-source">{item.sourceType}</span>
        {item.sourceName ? <span className="muted small">{item.sourceName.replace("[DISCOVERY] ", "")}</span> : null}
      </div>
      <div className="raw-card-title">
        {item.url ? (
          <a href={item.url} target="_blank" rel="noreferrer">{item.title}</a>
        ) : (
          item.title
        )}
      </div>
      {item.snippet ? <p className="raw-card-snippet small">{item.snippet}</p> : null}
      {role ? (
        <div className="role-policy small">
          <span className={role.canConfirmFacts ? "policy-yes" : "policy-no"}>
            {role.canConfirmFacts ? "✓ can confirm facts" : "✗ cannot confirm facts"}
          </span>
          {role.requiresCorroboration ? (
            <span className="policy-warn"> · requires corroboration</span>
          ) : null}
        </div>
      ) : null}
      {item.discoveryQuery ? <span className="discovery-tag small">matched: <em>{item.discoveryQuery}</em></span> : null}
    </li>
  );
}

function ReportColumn({
  title, testid, items, warning, render
}: {
  title: string;
  testid: string;
  items: Array<Record<string, unknown>>;
  warning?: string;
  render: (item: Record<string, unknown>) => React.ReactNode;
}) {
  return (
    <div className="report-column" data-testid={testid}>
      <h3>{title} <span className="muted small">({items?.length ?? 0})</span></h3>
      {warning ? <div className="warning-banner small">⚠ {warning}</div> : null}
      {items?.length ? (
        <ul className="report-list">
          {items.slice(0, 6).map((item, i) => <li key={i} className="card-row">{render(item)}</li>)}
        </ul>
      ) : (
        <p className="muted small">None.</p>
      )}
    </div>
  );
}
