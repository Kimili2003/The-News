"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ErrorState } from "@/components/common/ErrorState";
import { PipelineProgress } from "@/components/progress/PipelineProgress";
import { ForceGraph } from "@/components/workspace/ForceGraph";
import { buildApiUrl } from "@/lib/api/client";
import { safeExternalUrl } from "@/lib/safe-url";
import {
  askTopicGraphRag,
  cancelTopicRun,
  createTopicRunOnly,
  getTopicRunGraph,
  getTopicRunReport,
  listDiscoveryCategories,
  saveTopicRun,
  startTopicRunStream
} from "@/lib/api/intelligence";
import type {
  IntelligenceReportItem,
  TopicGraphNode,
  TopicGraphView,
  TopicRunCounts,
  TopicRunProgress,
  TopicRunStageEntry,
  TopicRunStatus
} from "@/types/intelligence";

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

type WorkflowStage = "idle" | "crawling" | "crawl_done" | "analyzing" | "complete" | "failed" | "cancelled";
type ResultTab = "brief" | "graph" | "ask";
type StreamConnectionState = "idle" | "connecting" | "connected" | "reconnecting" | "closed";
type DiscoveryCategory = {
  key: string;
  label: string;
  sourceType: string;
  evidenceLevel?: string;
  canConfirmFacts: boolean;
  ready: boolean;
  configurationHint?: string | null;
};
type DiscoverySummary = {
  requested?: string[];
  items_created?: number;
  skipped?: Array<{ source?: string | null; reason?: string | null }>;
  errors?: string[];
  write_blocked?: boolean;
};
type StreamTerminalPayload = {
  status?: TopicRunStatus;
  counts?: TopicRunCounts;
  errorMessage?: string | null;
  warnings?: string[];
  discovery?: DiscoverySummary | null;
};
type CollectionDiagnostic = {
  title: string;
  message: string;
  reasons: string[];
};

const EMPTY_COUNTS: TopicRunCounts = {
  rawItems: 0,
  claims: 0,
  evidence: 0,
  events: 0,
  graphNodes: 0,
  graphEdges: 0
};

const ROLE_ORDER = [
  "primary_confirms",
  "engineering_activity",
  "reports_event",
  "encyclopedic",
  "community_signal",
  "unverified_context",
  "unknown"
] as const;

const ROLE_DEFAULT_LABEL: Record<string, string> = {
  primary_confirms: "Primary evidence",
  engineering_activity: "Engineering activity",
  reports_event: "Reporting",
  encyclopedic: "Background context",
  community_signal: "Community signal",
  unverified_context: "Unverified",
  unknown: "Other"
};
const DEFAULT_DISCOVERY_CATEGORIES = [
  "news",
  "encyclopedia",
  "academic",
  "hackernews",
  "semantic_scholar"
];

const EXAMPLES = ["Humanoid robotics", "NVIDIA Blackwell", "AI export controls", "Canada immigration policy"];
const RESULT_TABS: ResultTab[] = ["brief", "graph", "ask"];
const MAX_COMBINED_TOPIC_LENGTH = 240;
const MAX_TOPIC_INPUT_LENGTH = 200;
const MAX_FOCUS_INPUT_LENGTH = 160;

function cleanDisplayText(value: unknown): string {
  let text = String(value ?? "")
    .replace(/&nbsp;/gi, " ")
    .replace(/&quot;/gi, "\"")
    .replace(/&#39;|&apos;/gi, "'")
    .replace(/&amp;/gi, "&")
    .replace(/&lt;/gi, "<")
    .replace(/&gt;/gi, ">");

  text = text.replace(/&#(x?)([0-9a-f]+);/gi, (entity, hexadecimal, digits) => {
    const codePoint = Number.parseInt(digits, hexadecimal ? 16 : 10);
    return Number.isFinite(codePoint) && codePoint <= 0x10ffff
      ? String.fromCodePoint(codePoint)
      : entity;
  });

  return text
    .replace(/<[^>]*>/g, " ")
    .replace(/&(?:#x?[0-9a-f]*)?$/i, "")
    .replace(/\s+/g, " ")
    .trim();
}

function diagnoseEmptyCollection(
  warnings: string[],
  discovery: DiscoverySummary | null
): CollectionDiagnostic {
  const skippedReasons = (discovery?.skipped ?? [])
    .map((item) => item.reason ?? "")
    .filter(Boolean);
  const text = [...warnings, ...skippedReasons, ...(discovery?.errors ?? [])]
    .join(" ")
    .toLowerCase();
  const reasons: string[] = [];

  const disabled =
    discovery?.write_blocked === true ||
    text.includes("real_ingestion_enabled") ||
    text.includes("external search is disabled");
  const credentials =
    text.includes("not configured") ||
    text.includes("credential") ||
    text.includes("client_id") ||
    text.includes("client_secret") ||
    text.includes("api key") ||
    text.includes("access token");
  const rateLimited =
    text.includes("rate limit") ||
    text.includes("too many requests") ||
    text.includes("429");
  const timedOut =
    text.includes("time budget") ||
    text.includes("timed out") ||
    text.includes("timeout");

  if (disabled) {
    reasons.push("External collection is disabled by the backend configuration.");
  }
  if (credentials) {
    reasons.push("One or more selected providers are missing credentials or configuration.");
  }
  if (rateLimited) {
    reasons.push("One or more providers rate-limited the search.");
  }
  if (timedOut) {
    reasons.push("The collection time budget expired before every search finished.");
  }
  if (!reasons.length && (discovery?.errors?.length ?? 0) > 0) {
    reasons.push("One or more providers returned an error.");
  }
  if (!reasons.length) {
    reasons.push("The selected providers returned no eligible matches for this topic.");
  }

  if (disabled) {
    return {
      title: "External collection is disabled",
      message: "Enable real ingestion in the backend, restart the API, and try again.",
      reasons
    };
  }
  if (credentials) {
    return {
      title: "A source provider needs setup",
      message: "Configure the selected provider credentials, restart the API, and retry the collection.",
      reasons
    };
  }
  if (rateLimited) {
    return {
      title: "Source providers were rate-limited",
      message: "Wait briefly, reduce the selected sources, or retry with a narrower topic.",
      reasons
    };
  }
  if (timedOut) {
    return {
      title: "Source collection timed out",
      message: "Retry with fewer source categories or a narrower topic.",
      reasons
    };
  }
  return {
    title: "No matching sources were found",
    message: "Broaden the topic, adjust the focus, or choose different source categories.",
    reasons
  };
}

export default function WorkspacePage() {
  const [topic, setTopic] = useState("");
  const [argument, setArgument] = useState("");
  const [runId, setRunId] = useState<string | null>(null);
  const [stage, setStage] = useState<WorkflowStage>("idle");
  const [stages, setStages] = useState<TopicRunStageEntry[]>([]);
  const [rawItems, setRawItems] = useState<LiveRawItem[]>([]);
  const [counts, setCounts] = useState<TopicRunCounts>(EMPTY_COUNTS);
  const [progress, setProgress] = useState<TopicRunProgress | null>(null);
  const [phaseStartedAt, setPhaseStartedAt] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<IntelligenceReportItem | null>(null);
  const [graph, setGraph] = useState<TopicGraphView | null>(null);
  const [selectedNode, setSelectedNode] = useState<TopicGraphNode | null>(null);
  const [resultTab, setResultTab] = useState<ResultTab>("brief");
  const [question, setQuestion] = useState("");
  const [qaLoading, setQaLoading] = useState(false);
  const [qaResult, setQaResult] = useState<{ answer: string; citations: Array<Record<string, unknown>>; status: string; limitations: string[] } | null>(null);
  const [categories, setCategories] = useState<DiscoveryCategory[]>([]);
  const [categoriesLoading, setCategoriesLoading] = useState(true);
  const [categoriesError, setCategoriesError] = useState<string | null>(null);
  const [realIngestionEnabled, setRealIngestionEnabled] = useState<boolean | null>(null);
  const [chosenCategories, setChosenCategories] = useState<Set<string>>(
    new Set(DEFAULT_DISCOVERY_CATEGORIES)
  );
  const [activeRoleFilter, setActiveRoleFilter] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [sourcesOpen, setSourcesOpen] = useState(true);
  const [connectionState, setConnectionState] = useState<StreamConnectionState>("idle");
  const [runWarnings, setRunWarnings] = useState<string[]>([]);
  const [discoverySummary, setDiscoverySummary] = useState<DiscoverySummary | null>(null);
  const sseRef = useRef<EventSource | null>(null);
  const operationGenerationRef = useRef(0);
  const categoryRequestGenerationRef = useRef(0);

  const loadDiscoveryCapabilities = useCallback(async () => {
    const requestGeneration = ++categoryRequestGenerationRef.current;
    setCategoriesLoading(true);
    setCategoriesError(null);

    try {
      const response = await listDiscoveryCategories();
      if (categoryRequestGenerationRef.current !== requestGeneration) return;
        setCategories(response.items);
        setRealIngestionEnabled(response.realIngestionEnabled);
        const readyKeys = new Set(
          response.items.filter((category) => category.ready).map((category) => category.key)
        );
        setChosenCategories((previous) => {
          const retained = [...previous].filter((key) => readyKeys.has(key));
          const fallback = response.items
            .filter((category) => category.ready)
            .slice(0, 4)
            .map((category) => category.key);
          return new Set(retained.length ? retained : fallback);
        });
    } catch {
      if (categoryRequestGenerationRef.current !== requestGeneration) return;
      setCategories([]);
      setChosenCategories(new Set());
      setRealIngestionEnabled(null);
      setCategoriesError(
        "Source availability could not be loaded. Check that the API is running, then retry."
      );
    } finally {
      if (categoryRequestGenerationRef.current === requestGeneration) {
        setCategoriesLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    void loadDiscoveryCapabilities();
    return () => {
      categoryRequestGenerationRef.current += 1;
    };
  }, [loadDiscoveryCapabilities]);

  const cleanup = useCallback(() => {
    if (sseRef.current) {
      sseRef.current.close();
      sseRef.current = null;
    }
  }, []);

  useEffect(
    () => () => {
      operationGenerationRef.current += 1;
      cleanup();
    },
    [cleanup]
  );

  useEffect(() => {
    if (!rawItems.length) return;
    setCounts((previous) => ({
      ...previous,
      rawItems: Math.max(previous.rawItems, rawItems.length)
    }));
  }, [rawItems.length]);

  async function openSse(
    id: string,
    phase: "crawl" | "analyze",
    generation: number,
    onTerminal: (status: TopicRunStatus) => void | Promise<void>
  ) {
    cleanup();
    if (operationGenerationRef.current !== generation) return;

    setConnectionState("connecting");
    const startResponse = await startTopicRunStream(id, phase);
    if (operationGenerationRef.current !== generation) return;

    const es = new EventSource(
      buildApiUrl(`/api/topic-runs/${id}/stream`, {
        phase,
        restarted:
          startResponse.started &&
          phase === "crawl" &&
          startResponse.status !== "pending"
            ? 1
            : undefined
      })
    );
    sseRef.current = es;
    const isCurrent = () =>
      operationGenerationRef.current === generation && sseRef.current === es;

    es.onopen = () => {
      if (isCurrent()) setConnectionState("connected");
    };

    es.addEventListener("stage", (event) => {
      if (!isCurrent()) return;
      try {
        const next = JSON.parse((event as MessageEvent).data) as TopicRunStageEntry;
        setStages((previous) => {
          const duplicate = previous.some((item) => item.stage === next.stage && item.status === next.status && item.at === next.at);
          return duplicate ? previous : [...previous, next];
        });
      } catch {
        // Ignore malformed progress frames; the terminal frame is authoritative.
      }
    });
    es.addEventListener("counts", (event) => {
      if (!isCurrent()) return;
      try {
        setCounts(JSON.parse((event as MessageEvent).data) as TopicRunCounts);
      } catch {
        // Keep the last valid count snapshot.
      }
    });
    es.addEventListener("progress", (event) => {
      if (!isCurrent()) return;
      try {
        const next = JSON.parse((event as MessageEvent).data) as TopicRunProgress;
        setProgress(next);
        if (next.counts) {
          setCounts((previous) => ({
            rawItems: Math.max(previous.rawItems, next.counts?.rawItems ?? 0),
            events: Math.max(previous.events, next.counts?.events ?? 0),
            claims: Math.max(previous.claims, next.counts?.claims ?? 0),
            evidence: Math.max(previous.evidence, next.counts?.evidence ?? 0),
            graphNodes: Math.max(previous.graphNodes, next.counts?.graphNodes ?? 0),
            graphEdges: Math.max(previous.graphEdges, next.counts?.graphEdges ?? 0)
          }));
        }
      } catch {
        // Keep the last valid progress snapshot.
      }
    });
    es.addEventListener("raw_item", (event) => {
      if (!isCurrent()) return;
      try {
        const item = JSON.parse((event as MessageEvent).data) as LiveRawItem;
        setRawItems((previous) => previous.some((existing) => existing.id === item.id) ? previous : [...previous, item]);
      } catch {
        // A single malformed item should not interrupt the run.
      }
    });
    es.addEventListener("terminal", (event) => {
      if (!isCurrent()) return;
      let terminalStatus: TopicRunStatus = "completed";
      try {
        const data = JSON.parse((event as MessageEvent).data) as StreamTerminalPayload;
        terminalStatus = data.status ?? "completed";
        if (data.counts) setCounts(data.counts);
        if (data.errorMessage) setError(data.errorMessage);
        setRunWarnings(data.warnings ?? []);
        setDiscoverySummary(data.discovery ?? null);
      } catch {
        // Continue with the successful default when the backend omits a body.
      }
      es.close();
      if (sseRef.current === es) sseRef.current = null;
      setConnectionState("closed");
      void onTerminal(terminalStatus);
    });
    es.addEventListener("timeout", () => {
      if (!isCurrent()) return;
      es.close();
      if (sseRef.current === es) sseRef.current = null;
      setConnectionState("closed");
      setError("Live progress timed out. The run may still be processing; open History to check its latest status.");
      setStage("failed");
    });
    es.onerror = () => {
      if (!isCurrent()) return;
      // Native EventSource will reconnect using the server-provided retry
      // interval. Keep the current run and progress visible while it does.
      setConnectionState("reconnecting");
    };
  }

  async function startCrawl() {
    const trimmedTopic = topic.trim();
    if (!trimmedTopic) return;
    if (categoriesLoading) {
      setError("Source availability is still loading. Wait a moment and try again.");
      return;
    }
    if (categoriesError) {
      setError("Source availability could not be loaded. Retry the source check before starting.");
      return;
    }
    if (!chosenCategories.size) {
      setError("Select at least one available source category before starting.");
      return;
    }
    const queryTopic = argument.trim() ? `${trimmedTopic} — ${argument.trim()}` : trimmedTopic;
    if (queryTopic.length > MAX_COMBINED_TOPIC_LENGTH) {
      setError(
        `Topic and focus together must be ${MAX_COMBINED_TOPIC_LENGTH} characters or fewer. Shorten the focus and try again.`
      );
      return;
    }

    const previousRunToCancel =
      runId && stage === "failed" ? runId : null;
    const generation = ++operationGenerationRef.current;
    cleanup();
    setRunId(null);
    setError(null);
    setStages([]);
    setRawItems([]);
    setCounts(EMPTY_COUNTS);
    setProgress(null);
    setReport(null);
    setGraph(null);
    setSelectedNode(null);
    setQaResult(null);
    setQaLoading(false);
    setResultTab("brief");
    setSaving(false);
    setSaved(false);
    setSourcesOpen(true);
    setActiveRoleFilter(null);
    setConnectionState("idle");
    setRunWarnings([]);
    setDiscoverySummary(null);
    setPhaseStartedAt(Date.now());
    setStage("crawling");
    if (previousRunToCancel) {
      void cancelTopicRun(previousRunToCancel).catch(() => undefined);
    }

    try {
      const created = await createTopicRunOnly(queryTopic, Array.from(chosenCategories));
      const id = created.topicRun.id;
      if (operationGenerationRef.current !== generation) {
        void cancelTopicRun(id).catch(() => undefined);
        return;
      }
      setRunId(id);
      await openSse(id, "crawl", generation, (status) => {
        if (operationGenerationRef.current !== generation) return;
        if (status === "failed") {
          setStage("failed");
          return;
        }
        if (status === "cancelled") {
          setStage("cancelled");
          return;
        }
        setSourcesOpen(false);
        setStage("crawl_done");
      });
    } catch (reason) {
      if (operationGenerationRef.current !== generation) return;
      setConnectionState("closed");
      setError(reason instanceof Error ? reason.message : String(reason));
      setStage("failed");
    }
  }

  async function startAnalysis() {
    if (!runId) return;
    const id = runId;
    const generation = ++operationGenerationRef.current;
    setError(null);
    setProgress(null);
    setPhaseStartedAt(Date.now());
    setStage("analyzing");
    try {
      await openSse(id, "analyze", generation, async (status) => {
        if (operationGenerationRef.current !== generation) return;
        if (status === "failed") {
          setStage("failed");
          return;
        }
        if (status === "cancelled") {
          setStage("cancelled");
          return;
        }

        const [reportResult, graphResult] = await Promise.allSettled([
          getTopicRunReport(id),
          getTopicRunGraph(id)
        ]);
        if (operationGenerationRef.current !== generation) return;

        if (reportResult.status === "fulfilled") {
          setReport(reportResult.value.report);
        }
        if (graphResult.status === "fulfilled") {
          setGraph(graphResult.value.graph);
        }
        if (reportResult.status === "rejected" || graphResult.status === "rejected") {
          setError(
            "Analysis finished, but one or more result views could not be loaded. Open History to view the saved run."
          );
        }
        setStage("complete");
      });
    } catch (reason) {
      if (operationGenerationRef.current !== generation) return;
      setConnectionState("closed");
      setError(reason instanceof Error ? reason.message : String(reason));
      setStage("failed");
    }
  }

  function reset() {
    const generation = ++operationGenerationRef.current;
    const runToCancel =
      runId && (stage === "crawling" || stage === "analyzing" || stage === "failed")
        ? runId
        : null;
    cleanup();
    setRunId(null);
    setStage("idle");
    setStages([]);
    setRawItems([]);
    setCounts(EMPTY_COUNTS);
    setProgress(null);
    setReport(null);
    setGraph(null);
    setSelectedNode(null);
    setQaResult(null);
    setQaLoading(false);
    setError(null);
    setSaving(false);
    setSaved(false);
    setActiveRoleFilter(null);
    setPhaseStartedAt(null);
    setConnectionState("idle");
    setRunWarnings([]);
    setDiscoverySummary(null);
    if (runToCancel) {
      cancelTopicRun(runToCancel).catch((reason) => {
        if (operationGenerationRef.current !== generation) return;
        setError(
          `The view was reset, but the backend run could not be cancelled: ${
            reason instanceof Error ? reason.message : String(reason)
          }`
        );
      });
    }
  }

  async function ask() {
    const nextQuestion = question.trim();
    if (!runId || !nextQuestion) return;
    const generation = operationGenerationRef.current;
    setQaLoading(true);
    setQaResult(null);
    try {
      const response = await askTopicGraphRag(runId, nextQuestion);
      if (operationGenerationRef.current !== generation) return;
      setQaResult({
        answer: response.answer,
        citations: response.citations ?? [],
        status: response.status,
        limitations: response.limitations ?? []
      });
    } catch (reason) {
      if (operationGenerationRef.current !== generation) return;
      setError(reason instanceof Error ? reason.message : String(reason));
    } finally {
      if (operationGenerationRef.current === generation) setQaLoading(false);
    }
  }

  async function saveRun() {
    if (!runId) return;
    const generation = operationGenerationRef.current;
    setSaving(true);
    try {
      await saveTopicRun(runId);
      if (operationGenerationRef.current !== generation) return;
      setSaved(true);
    } catch (reason) {
      if (operationGenerationRef.current !== generation) return;
      setError(reason instanceof Error ? reason.message : String(reason));
    } finally {
      if (operationGenerationRef.current === generation) setSaving(false);
    }
  }

  const inputDisabled = stage !== "idle" && stage !== "failed";
  const crawlStages = useMemo(
    () =>
      stages.filter((item) =>
        ["planning", "source_planning", "discovering_sources", "discovery", "ingestion", "crawl"].includes(item.stage)
      ),
    [stages]
  );
  const analysisStages = useMemo(() => stages.filter((item) => !crawlStages.includes(item)), [crawlStages, stages]);
  const emptyCollectionDiagnostic = useMemo(
    () => diagnoseEmptyCollection(runWarnings, discoverySummary),
    [discoverySummary, runWarnings]
  );
  const readyCategoryCount = useMemo(
    () => categories.filter((category) => category.ready).length,
    [categories]
  );
  const collectionStats = useMemo(() => {
    const publishers = new Set(
      rawItems.map((item) => item.publisher || item.sourceName || item.sourceType)
    );
    const sourceFamilies = new Set(
      rawItems.map((item) => item.discoveryCategory || item.sourceType)
    );
    const evidenceRoles = new Set(
      rawItems.map((item) => item.evidenceRole?.code).filter(Boolean)
    );
    const factCapable = rawItems.filter(
      (item) => item.evidenceRole?.canConfirmFacts
    ).length;
    return {
      publishers: publishers.size,
      sourceFamilies: sourceFamilies.size,
      evidenceRoles: evidenceRoles.size,
      factCapable
    };
  }, [rawItems]);

  function handleResultTabKeyDown(event: React.KeyboardEvent<HTMLButtonElement>) {
    if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
    event.preventDefault();
    const currentIndex = RESULT_TABS.indexOf(resultTab);
    const nextIndex =
      event.key === "Home"
        ? 0
        : event.key === "End"
          ? RESULT_TABS.length - 1
          : event.key === "ArrowRight"
            ? (currentIndex + 1) % RESULT_TABS.length
            : (currentIndex - 1 + RESULT_TABS.length) % RESULT_TABS.length;
    const nextTab = RESULT_TABS[nextIndex];
    setResultTab(nextTab);
    document.getElementById(`result-tab-${nextTab}`)?.focus();
  }

  return (
    <div className="analysis-page">
      <section className="analysis-hero">
        <div className="analysis-hero-copy">
          <span className="eyebrow">Live evidence intelligence</span>
          <h1>Search the web.<br /><em>Trace every claim.</em></h1>
          <p>
            Fan one question across news, papers, code, and community sources.
            THENEWS separates primary evidence from reporting and signals, then
            builds a cited brief, evidence graph, and grounded Q&amp;A.
          </p>
          <div className="analysis-capability-tags" aria-label="Analysis outputs">
            <span>Claim-level citations</span>
            <span>Evidence gaps</span>
            <span>RAG + GraphRAG</span>
          </div>
        </div>
        <div className="evidence-engine" aria-label="Evidence engine capabilities">
          <header>
            <span>Evidence engine</span>
            <strong className={realIngestionEnabled === false ? "is-offline" : ""}>
              {realIngestionEnabled === false ? "Offline" : "Live"}
            </strong>
          </header>
          <ol>
            <li>
              <span>01</span>
              <div>
                <strong>Federated discovery</strong>
                <small>
                  {categoriesLoading
                    ? "Checking public connectors"
                    : `${readyCategoryCount} source families ready`}
                </small>
              </div>
            </li>
            <li>
              <span>02</span>
              <div>
                <strong>Evidence policy</strong>
                <small>Primary · reporting · context · signal</small>
              </div>
            </li>
            <li>
              <span>03</span>
              <div>
                <strong>Grounded synthesis</strong>
                <small>Claims → citations → graph → answers</small>
              </div>
            </li>
          </ol>
        </div>
      </section>

      <form
        className="analysis-composer"
        aria-busy={stage === "crawling" || stage === "analyzing"}
        onSubmit={(event) => {
          event.preventDefault();
          void startCrawl();
        }}
      >
        {realIngestionEnabled === false ? (
          <div className="search-config-warning" role="alert">
            External search is disabled in the backend. Set{" "}
            <code>REAL_INGESTION_ENABLED=true</code>, then restart the API.
          </div>
        ) : null}
        <div className="composer-main">
          <label>
            <span>What do you want to understand?</span>
            <input
              data-testid="workspace-topic"
              value={topic}
              onChange={(event) => setTopic(event.target.value)}
              maxLength={MAX_TOPIC_INPUT_LENGTH}
              placeholder="A company, technology, policy, event…"
              disabled={inputDisabled}
              aria-describedby="research-input-help external-search-disclosure"
              autoFocus
            />
          </label>
          <label>
            <span>Focus <small>optional</small></span>
            <input
              data-testid="workspace-argument"
              value={argument}
              onChange={(event) => setArgument(event.target.value)}
              maxLength={MAX_FOCUS_INPUT_LENGTH}
              placeholder="A specific claim, angle, or time period"
              disabled={inputDisabled}
              aria-describedby="research-input-help external-search-disclosure"
            />
          </label>
          <span className="sr-only" id="research-input-help">
            Topic and focus together may contain up to {MAX_COMBINED_TOPIC_LENGTH} characters.
          </span>
          {stage === "idle" || stage === "failed" ? (
            <button
              className="primary-button composer-submit"
              data-testid="workspace-start"
              disabled={
                !topic.trim() ||
                chosenCategories.size === 0 ||
                realIngestionEnabled === false ||
                categoriesLoading ||
                Boolean(categoriesError)
              }
              type="submit"
            >
              Begin research <span aria-hidden="true">→</span>
            </button>
          ) : (
            <button className="secondary-button composer-submit" data-testid="workspace-reset" onClick={reset} type="button">New analysis</button>
          )}
        </div>

        <div className="composer-options">
          {categoriesLoading ? (
            <span className="category-status" role="status">
              <span className="loading-indicator" aria-hidden="true" />
              Checking source availability…
            </span>
          ) : categoriesError ? (
            <span className="category-status category-status-error" role="alert">
              <span>{categoriesError}</span>
              <button onClick={() => void loadDiscoveryCapabilities()} type="button">
                Retry
              </button>
            </span>
          ) : categories.length ? (
            <fieldset className="category-picker" data-testid="workspace-categories">
              <legend>
                Evidence sources
                <small>{chosenCategories.size} selected · {readyCategoryCount} ready</small>
              </legend>
              {categories.map((category) => (
                <label
                  className={`category-chip ${chosenCategories.has(category.key) ? "on" : ""} ${category.ready ? "" : "is-unavailable"}`}
                  key={category.key}
                  title={category.ready ? undefined : category.configurationHint ?? "Backend configuration is required."}
                >
                  <input
                    aria-describedby={
                      category.ready ? undefined : `category-hint-${category.key}`
                    }
                    checked={chosenCategories.has(category.key)}
                    disabled={inputDisabled || !category.ready}
                    onChange={() => setChosenCategories((previous) => {
                      const next = new Set(previous);
                      if (next.has(category.key)) next.delete(category.key);
                      else next.add(category.key);
                      return next;
                    })}
                    type="checkbox"
                  />
                  <span>{category.label}</span>
                  {category.ready ? (
                    <b>
                      {category.canConfirmFacts
                        ? "Primary"
                        : category.evidenceLevel === "community_signal" ||
                            category.sourceType === "forum" ||
                            category.sourceType === "social"
                          ? "Signal"
                          : "Context"}
                    </b>
                  ) : null}
                  {!category.ready ? (
                    <small id={`category-hint-${category.key}`}>
                      Setup required
                      <span className="sr-only">
                        . {category.configurationHint ?? "Backend configuration is required."}
                      </span>
                    </small>
                  ) : null}
                </label>
              ))}
            </fieldset>
          ) : (
            <span className="composer-note" role="status">
              No source categories are available.
            </span>
          )}
          {stage === "idle" ? (
            <div className="example-row" aria-label="Example topics">
              <span>Try</span>
              {EXAMPLES.map((example) => (
                <button key={example} onClick={() => { setTopic(example); setArgument(""); }} type="button">{example}</button>
              ))}
            </div>
          ) : null}
          {!categoriesLoading &&
          !categoriesError &&
          categories.length > 0 &&
          chosenCategories.size === 0 ? (
            <p className="category-selection-warning" role="status">
              Select at least one available source to begin.
            </p>
          ) : null}
          <p className="external-search-disclosure" id="external-search-disclosure">
            Your topic and focus are sent to the selected third-party search providers. Do not enter confidential information.
          </p>
        </div>
      </form>

      {error ? (
        <div className="analysis-error">
          <ErrorState message={error} />
          {runId ? <Link href={`/topic-runs/${runId}`}>Check this run in History →</Link> : null}
        </div>
      ) : null}

      {stage === "crawling" || stage === "crawl_done" ? (
        <PipelineProgress
          active={stage === "crawling"}
          complete={stage === "crawl_done"}
          connectionState={connectionState}
          counts={counts}
          phase="crawl"
          progress={progress?.phase === "crawl" ? progress : null}
          stages={crawlStages}
          startedAt={phaseStartedAt}
        />
      ) : null}

      {rawItems.length ? (
        <section className="source-collection" data-testid="workspace-crawl-section">
          <header>
            <div>
              <span className="eyebrow">Live collection</span>
              <h2>{rawItems.length} sources found</h2>
            </div>
            <span>Every item retains its source, role, and discovery query.</span>
          </header>
          <dl className="collection-proof" aria-label="Collection coverage">
            <div><dd>{collectionStats.publishers}</dd><dt>publishers</dt></div>
            <div><dd>{collectionStats.sourceFamilies}</dd><dt>source families</dt></div>
            <div><dd>{collectionStats.factCapable}</dd><dt>primary-capable items</dt></div>
            <div><dd>{collectionStats.evidenceRoles}</dd><dt>evidence roles</dt></div>
          </dl>
          <details open={sourcesOpen} onToggle={(event) => setSourcesOpen(event.currentTarget.open)}>
            <summary>{sourcesOpen ? "Hide source review" : "Review sources and evidence roles"}</summary>
            <RoleGroupedItems items={rawItems} activeRole={activeRoleFilter} onRoleSelect={setActiveRoleFilter} />
          </details>

          {stage === "crawl_done" ? (
            <div className="analysis-next-step">
              <div>
                <strong>The collection is ready.</strong>
                <span>Analysis extracts claims, checks support, builds relationships, and writes the cited brief.</span>
              </div>
              <button className="primary-button" data-testid="workspace-analyze" disabled={!rawItems.length} onClick={() => void startAnalysis()} type="button">
                Analyze collection <span aria-hidden="true">→</span>
              </button>
            </div>
          ) : null}
        </section>
      ) : null}

      {stage === "crawl_done" && rawItems.length === 0 ? (
        <section className="state state-error" data-testid="workspace-no-sources">
          <h2>{emptyCollectionDiagnostic.title}</h2>
          <p>{emptyCollectionDiagnostic.message}</p>
          <ul className="collection-diagnostic-reasons">
            {emptyCollectionDiagnostic.reasons.map((reason) => (
              <li key={reason}>{reason}</li>
            ))}
          </ul>
          <button className="primary-button" onClick={reset} type="button">
            Start a new analysis
          </button>
        </section>
      ) : null}

      {stage === "analyzing" ? (
        <PipelineProgress
          active
          connectionState={connectionState}
          counts={counts}
          phase="analyze"
          progress={progress?.phase === "analyze" ? progress : null}
          stages={analysisStages}
          startedAt={phaseStartedAt}
        />
      ) : null}

      {stage === "complete" && report ? (
        <section className="analysis-results" data-testid="workspace-report">
          <header className="results-header">
            <div>
              <span className="eyebrow">Analysis complete</span>
              <h2>{report.title || topic}</h2>
              <p>{report.executiveSummary || "The run completed without an executive summary."}</p>
            </div>
            <div className="results-actions">
              {runId ? <Link className="secondary-button" href={`/topic-runs/${runId}`}>Full record</Link> : null}
              {!saved ? <button className="primary-button" data-testid="workspace-save" disabled={saving} onClick={() => void saveRun()} type="button">{saving ? "Saving…" : "Keep this run"}</button> : <span className="saved-indicator" role="status">Saved to history</span>}
            </div>
          </header>

          <dl className="result-proof" aria-label="Analysis output">
            <div>
              <dd>
                {report.confirmedFindings.length +
                  report.reportedClaims.length +
                  report.communitySignals.length +
                  report.disputedPoints.length}
              </dd>
              <dt>claims assessed</dt>
            </div>
            <div><dd>{report.citations.length}</dd><dt>linked citations</dt></div>
            <div><dd>{report.sourceSummary.length}</dd><dt>evidence sources</dt></div>
            <div>
              <dd>{Number(report.graphSummary.nodes ?? graph?.nodes.length ?? 0)}</dd>
              <dt>graph nodes</dt>
            </div>
            <div>
              <dd>{Number(report.graphSummary.edges ?? graph?.edges.length ?? 0)}</dd>
              <dt>graph links</dt>
            </div>
          </dl>

          <nav className="result-tabs" aria-label="Analysis results" role="tablist">
            <button
              aria-controls="result-panel-brief"
              aria-selected={resultTab === "brief"}
              className={resultTab === "brief" ? "is-active" : ""}
              id="result-tab-brief"
              onClick={() => setResultTab("brief")}
              onKeyDown={handleResultTabKeyDown}
              role="tab"
              tabIndex={resultTab === "brief" ? 0 : -1}
              type="button"
            >
              Brief
            </button>
            <button
              aria-controls="result-panel-graph"
              aria-selected={resultTab === "graph"}
              className={resultTab === "graph" ? "is-active" : ""}
              id="result-tab-graph"
              onClick={() => setResultTab("graph")}
              onKeyDown={handleResultTabKeyDown}
              role="tab"
              tabIndex={resultTab === "graph" ? 0 : -1}
              type="button"
            >
              Evidence graph
            </button>
            <button
              aria-controls="result-panel-ask"
              aria-selected={resultTab === "ask"}
              className={resultTab === "ask" ? "is-active" : ""}
              id="result-tab-ask"
              onClick={() => setResultTab("ask")}
              onKeyDown={handleResultTabKeyDown}
              role="tab"
              tabIndex={resultTab === "ask" ? 0 : -1}
              type="button"
            >
              Ask the graph
            </button>
          </nav>

          {resultTab === "brief" ? (
            <div
              aria-labelledby="result-tab-brief"
              id="result-panel-brief"
              role="tabpanel"
              tabIndex={0}
            >
              <BriefView report={report} />
            </div>
          ) : null}

          {resultTab === "graph" ? (
            <div
              aria-labelledby="result-tab-graph"
              id="result-panel-graph"
              role="tabpanel"
              tabIndex={0}
            >
              {graph ? (
                <div className="result-panel" data-testid="workspace-graph">
                  <div className="result-panel-heading">
                    <div><h3>Evidence graph</h3><p>Follow the connections between claims, evidence, events, entities, and sources.</p></div>
                    <span>{graph.nodes.length} nodes · {graph.edges.length} links</span>
                  </div>
                  <ForceGraph graph={graph} onNodeClick={setSelectedNode} />
                  {selectedNode ? (
                    <div className="node-detail" data-testid="workspace-node-detail" role="status">
                      <span>{selectedNode.type.replaceAll("_", " ")}</span>
                      <strong>{selectedNode.label}</strong>
                    </div>
                  ) : <p className="muted small">Select a node to inspect its label and record type.</p>}
                </div>
              ) : <p className="result-empty">No graph was produced for this run.</p>}
            </div>
          ) : null}

          {resultTab === "ask" && runId ? (
            <div
              aria-labelledby="result-tab-ask"
              id="result-panel-ask"
              role="tabpanel"
              tabIndex={0}
            >
              <div className="result-panel" data-testid="workspace-qa">
                <div className="result-panel-heading">
                  <div><h3>Ask the evidence graph</h3><p>Answers stay scoped to this run and should return citations or an evidence limitation.</p></div>
                </div>
                <form className="qa-form" onSubmit={(event) => { event.preventDefault(); void ask(); }}>
                  <label className="sr-only" htmlFor="graph-question">Question</label>
                  <input
                    id="graph-question"
                    data-testid="workspace-qa-input"
                    value={question}
                    onChange={(event) => setQuestion(event.target.value)}
                    placeholder="What is best supported? Where do sources disagree?"
                  />
                  <button className="primary-button" data-testid="workspace-qa-ask" disabled={qaLoading || !question.trim()} type="submit">{qaLoading ? "Searching…" : "Ask"}</button>
                </form>
                {qaResult ? <AnswerView result={qaResult} /> : null}
              </div>
            </div>
          ) : null}
        </section>
      ) : null}

      {stage === "complete" && !report ? (
        <section className="state state-error" role="status">
          <h2>The analysis finished, but the brief could not be displayed</h2>
          <p>Open the full record in History to retry loading the saved result.</p>
          {runId ? <Link className="primary-button" href={`/topic-runs/${runId}`}>Open full record</Link> : null}
        </section>
      ) : null}

      {stage === "cancelled" ? (
        <section className="state state-cancelled" role="status">
          <h2>This run was cancelled</h2>
          <p>Any completed collection work remains available in History. Start again whenever you are ready.</p>
          <div className="state-actions">
            <button className="primary-button" onClick={reset} type="button">
              Start a new analysis
            </button>
            {runId ? <Link className="secondary-button" href={`/topic-runs/${runId}`}>Open run history</Link> : null}
          </div>
        </section>
      ) : null}
    </div>
  );
}

function BriefView({ report }: { report: IntelligenceReportItem }) {
  const visibleGaps = report.evidenceGaps.slice(0, 8);

  return (
    <div className="brief-layout">
      <div className="brief-main">
        <ReportColumn title="Confirmed findings" items={report.confirmedFindings} render={(item) => <EvidenceClaim item={item} />} />
        <ReportColumn title="Reported claims" items={report.reportedClaims} render={(item) => <EvidenceClaim item={item} />} />
        <ReportColumn title="Community signals" items={report.communitySignals} render={(item) => <EvidenceClaim item={item} />} />
        <ReportColumn title="Disputed or unclear" items={report.disputedPoints} render={(item) => <EvidenceClaim item={item} />} />
      </div>
      <aside className="brief-aside">
        <div className="brief-stat"><strong>{report.citations.length}</strong><span>Citations</span></div>
        <div className="brief-stat"><strong>{report.evidenceGaps.length}</strong><span>Evidence gaps</span></div>
        <div className="brief-source-coverage">
          <h3>Source coverage</h3>
          <ul>
            {report.sourceSummary.slice(0, 8).map((source, index) => (
              <li key={String(source.id ?? index)}>
                <span>{String(source.name ?? "Evidence source").replace("[DISCOVERY] ", "")}</span>
                <small>{String(source.sourceType ?? "source").replaceAll("_", " ")}</small>
              </li>
            ))}
          </ul>
        </div>
        <ReportColumn title="Priority evidence gaps" compact items={visibleGaps} render={(item) => (
          <div>
            <span>{String(item.description ?? "Unspecified evidence gap")}</span>
            <small>{String(item.gapType ?? item.gap_type ?? "gap").replaceAll("_", " ")}</small>
          </div>
        )} />
        {report.evidenceGaps.length > visibleGaps.length ? (
          <p className="brief-overflow-note">
            Showing {visibleGaps.length} of {report.evidenceGaps.length} open gaps.
            The full record keeps every gap.
          </p>
        ) : null}
        {report.limitations.length ? (
          <div className="limitations">
            <h3>Limitations</h3>
            <ul>{report.limitations.map((item, index) => <li key={index}>{item}</li>)}</ul>
          </div>
        ) : null}
      </aside>
    </div>
  );
}

function EvidenceClaim({ item }: { item: Record<string, unknown> }) {
  const citations = Array.isArray(item.citations)
    ? (item.citations as Array<Record<string, unknown>>)
    : [];
  const rawStatus = String(item.status ?? item.claimType ?? "reported");
  const status = rawStatus.replaceAll("_", " ");
  const confidence =
    typeof item.confidenceScore === "number"
      ? Math.round(item.confidenceScore <= 1 ? item.confidenceScore * 100 : item.confidenceScore)
      : null;
  const showConfidence =
    confidence !== null && ["confirmed", "supported"].includes(rawStatus);

  return (
    <article className="evidence-claim">
      <p>{cleanDisplayText(item.text ?? item.claim ?? "Claim text unavailable")}</p>
      <div className="evidence-claim-meta">
        <span>{status}</span>
        {showConfidence ? <span>{confidence}% confidence</span> : null}
        <span>{citations.length} linked source{citations.length === 1 ? "" : "s"}</span>
      </div>
      {citations.length ? (
        <details>
          <summary>Inspect supporting evidence</summary>
          <ol>
            {citations.slice(0, 4).map((citation, index) => {
              const href = safeExternalUrl(citation.url);
              return (
                <li key={String(citation.evidenceId ?? index)}>
                  <div>
                    <strong>{String(citation.sourceName ?? "Evidence source").replace("[DISCOVERY] ", "")}</strong>
                    <small>{String(citation.supportType ?? "mentions").replaceAll("_", " ")}</small>
                  </div>
                  {citation.evidenceText ? (
                    <blockquote>{cleanDisplayText(citation.evidenceText)}</blockquote>
                  ) : null}
                  {href ? (
                    <a href={href} rel="noopener noreferrer" target="_blank">
                      Open original<span className="sr-only"> in a new tab</span>
                    </a>
                  ) : null}
                </li>
              );
            })}
          </ol>
        </details>
      ) : (
        <span className="evidence-claim-warning">No citation attached</span>
      )}
    </article>
  );
}

function AnswerView({ result }: { result: { answer: string; citations: Array<Record<string, unknown>>; status: string; limitations: string[] } }) {
  return (
    <div className="qa-result" data-testid="workspace-qa-result" role="status">
      {result.status === "insufficient_evidence" ? <div className="evidence-warning">Insufficient evidence for a supported answer</div> : null}
      <p>{result.answer}</p>
      {result.citations.length ? (
        <ol className="citation-list">
          {result.citations.slice(0, 20).map((citation, index) => {
            const href = safeExternalUrl(citation.url);
            return (
              <li key={index}>
                <span>{String(citation.sourceName ?? citation.sourceId ?? "Source")}</span>
                <small>{String(citation.supportType ?? "support").replaceAll("_", " ")}</small>
                {href ? (
                  <a href={href} rel="noopener noreferrer" target="_blank">
                    Open source<span className="sr-only"> in a new tab</span>
                  </a>
                ) : null}
              </li>
            );
          })}
        </ol>
      ) : null}
      {result.limitations.length ? <ul className="limitations-list">{result.limitations.map((item, index) => <li key={index}>{item}</li>)}</ul> : null}
    </div>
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
  const groups: Record<string, LiveRawItem[]> = {};
  for (const item of items) {
    const code = item.evidenceRole?.code ?? "unknown";
    (groups[code] = groups[code] ?? []).push(item);
  }
  const presentRoles = ROLE_ORDER.filter((role) => groups[role]?.length);
  const otherRoles = Object.keys(groups).filter((role) => !ROLE_ORDER.includes(role as (typeof ROLE_ORDER)[number]));
  const orderedRoles = [...presentRoles, ...otherRoles];

  return (
    <div className="source-review" data-testid="workspace-raw-items">
      <div className="role-summary" data-testid="role-summary">
        <button aria-pressed={activeRole === null} className={activeRole === null ? "on" : ""} onClick={() => onRoleSelect(null)} type="button">All <span>{items.length}</span></button>
        {orderedRoles.map((code) => (
          <button
            aria-pressed={activeRole === code}
            className={activeRole === code ? "on" : ""}
            data-testid={`role-chip-${code}`}
            key={code}
            onClick={() => onRoleSelect(activeRole === code ? null : code)}
            type="button"
          >
            {groups[code][0]?.evidenceRole?.label ?? ROLE_DEFAULT_LABEL[code] ?? code} <span>{groups[code].length}</span>
          </button>
        ))}
      </div>
      <div className="source-grid">
        {orderedRoles
          .filter((code) => activeRole === null || activeRole === code)
          .flatMap((code) => groups[code])
          .map((item) => <RawItemCard item={item} key={item.id} />)}
      </div>
    </div>
  );
}

function RawItemCard({ item }: { item: LiveRawItem }) {
  const href = safeExternalUrl(item.url);

  return (
    <article className="source-card" data-testid="raw-card">
      <div>
        <span>{item.evidenceRole?.label ?? ROLE_DEFAULT_LABEL.unknown}</span>
        <small>{item.publisher || item.sourceName?.replace("[DISCOVERY] ", "") || item.sourceType}</small>
      </div>
      <h3>
        {href ? (
          <a href={href} rel="noopener noreferrer" target="_blank">
            {cleanDisplayText(item.title)}<span className="sr-only"> (opens in a new tab)</span>
          </a>
        ) : cleanDisplayText(item.title)}
      </h3>
      {item.snippet ? <p>{cleanDisplayText(item.snippet)}</p> : null}
      <footer>
        <span>{item.evidenceRole?.canConfirmFacts ? "Can support facts" : "Context or signal"}</span>
        {item.evidenceRole?.requiresCorroboration ? <span>Needs corroboration</span> : null}
      </footer>
    </article>
  );
}

function ReportColumn({
  title,
  items,
  render,
  compact = false
}: {
  title: string;
  items: Array<Record<string, unknown>>;
  render: (item: Record<string, unknown>) => React.ReactNode;
  compact?: boolean;
}) {
  return (
    <section className={`brief-section ${compact ? "is-compact" : ""}`}>
      <header><h3>{title}</h3><span>{items?.length ?? 0}</span></header>
      {items?.length ? <ul>{items.slice(0, compact ? 6 : 8).map((item, index) => <li key={index}>{render(item)}</li>)}</ul> : <p>No items in this section.</p>}
    </section>
  );
}
