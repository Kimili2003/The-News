"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { listTopicRuns } from "@/lib/api/intelligence";
import type { TopicRunItem, TopicRunStatus } from "@/types/intelligence";

const ACTIVE_STATUSES = new Set<TopicRunStatus>([
  "pending",
  "planning",
  "discovering_sources",
  "ingesting",
  "extracting",
  "scoring",
  "clustering",
  "building_graph",
  "generating_report",
  "evaluating"
]);

function isCrawlReady(run: TopicRunItem) {
  if (run.status !== "ingesting") return false;
  const stages = run.metadata?.stages;
  return (
    Array.isArray(stages) &&
    stages.some(
      (entry) =>
        entry &&
        typeof entry === "object" &&
        "stage" in entry &&
        "status" in entry &&
        entry.stage === "crawl" &&
        entry.status === "succeeded"
    )
  );
}

function statusLabel(status: TopicRunStatus, crawlReady = false) {
  if (crawlReady) return "Ready to analyze";
  if (ACTIVE_STATUSES.has(status)) return "In progress";
  if (status === "partial_success") return "Partial";
  if (status === "needs_review") return "Review";
  return status.charAt(0).toUpperCase() + status.slice(1);
}

function formatDate(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Date unavailable";
  return new Intl.DateTimeFormat("en", {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit"
  }).format(date);
}

function validDateTime(value: string) {
  return Number.isNaN(Date.parse(value)) ? undefined : value;
}

function formatDuration(start?: string | null, end?: string | null) {
  if (!start || !end) return null;
  const startTime = Date.parse(start);
  const endTime = Date.parse(end);
  if (Number.isNaN(startTime) || Number.isNaN(endTime)) return null;
  const seconds = Math.max(0, Math.round((endTime - startTime) / 1000));
  if (seconds < 60) return `${seconds}s`;
  return `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
}

function wasInterruptedByRestart(run: TopicRunItem) {
  return (
    run.status === "failed" &&
    run.errorMessage?.toLocaleLowerCase().includes(
      "pipeline was interrupted by a backend restart"
    ) === true
  );
}

export default function TopicRunsPage() {
  const [items, setItems] = useState<TopicRunItem[] | null>(null);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [showFailed, setShowFailed] = useState(true);

  function load() {
    setError(null);
    setItems(null);
    listTopicRuns({ limit: 100 })
      .then((response) => {
        setItems(response.items as TopicRunItem[]);
        setTotal(response.total);
      })
      .catch((reason: Error) => setError(reason.message));
  }

  useEffect(load, []);

  const visible = useMemo(() => {
    const needle = query.trim().toLocaleLowerCase();
    return (items ?? []).filter((item) => {
      if (!showFailed && item.status === "failed") return false;
      return !needle || `${item.topic} ${item.normalizedTopic}`.toLocaleLowerCase().includes(needle);
    });
  }, [items, query, showFailed]);

  const completed = items?.filter((item) => item.status === "completed").length ?? 0;
  const active = items?.filter((item) => ACTIVE_STATUSES.has(item.status) && !isCrawlReady(item)).length ?? 0;

  return (
    <div className="history-page" aria-busy={items === null && !error}>
      <section className="page-intro history-intro">
        <div>
          <span className="eyebrow">History</span>
          <h1>Every research run, in one place.</h1>
          <p>Return to a brief, inspect its evidence graph, or check the latest progress of work still underway.</p>
        </div>
        <Link className="primary-button" href="/workspace">New analysis</Link>
      </section>

      <section className="history-summary">
        <span><strong>{items === null ? "—" : total}</strong> total runs</span>
        <span><strong>{items === null ? "—" : completed}</strong> completed in view</span>
        <span><strong>{items === null ? "—" : active}</strong> in progress in view</span>
      </section>

      <section className="history-toolbar" aria-label="History controls">
        <label className="search-field">
          <span className="sr-only">Search history</span>
          <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search by topic…" type="search" />
        </label>
        <label className="checkbox-control">
          <input checked={showFailed} onChange={(event) => setShowFailed(event.target.checked)} type="checkbox" />
          Show failed runs
        </label>
      </section>

      {error ? <ErrorState message={error} onRetry={load} /> : null}
      {!error && items === null ? <LoadingState message="Loading analysis history…" /> : null}
      {!error && items && visible.length === 0 ? <EmptyState message={items.length ? "No runs match this search." : "No analyses yet. Begin with a topic to create your first brief."} /> : null}
      {!error && items ? (
        <p className="sr-only" role="status" aria-live="polite">
          {visible.length} {visible.length === 1 ? "run" : "runs"} shown.
        </p>
      ) : null}
      {!error && items && total > items.length ? (
        <p className="muted small">Showing the newest {items.length} of {total} runs.</p>
      ) : null}

      {!error && visible.length ? (
        <div className="history-list" data-testid="topic-runs-list">
          {visible.map((run) => {
            const interrupted = wasInterruptedByRestart(run);
            const duration = interrupted ? null : formatDuration(run.startedAt, run.finishedAt);
            const crawlReady = isCrawlReady(run);
            return (
              <article className="history-card" key={run.id}>
                <div className="history-date">
                  <time dateTime={validDateTime(run.createdAt)}>{formatDate(run.createdAt)}</time>
                  {interrupted ? <span className="history-interrupted">Interrupted</span> : duration ? <span>{duration}</span> : null}
                </div>
                <div className="history-content">
                  <div>
                    <span className={`run-status run-status-${crawlReady ? "ready" : ACTIVE_STATUSES.has(run.status) ? "active" : run.status}`}>
                      {ACTIVE_STATUSES.has(run.status) && !crawlReady ? <i aria-hidden="true" /> : null}
                      {statusLabel(run.status, crawlReady)}
                    </span>
                    <span className="run-language">{run.language.toUpperCase()}</span>
                  </div>
                  <h2><Link href={`/topic-runs/${run.id}`}>{run.topic}</Link></h2>
                  {run.errorMessage ? <p className="history-error">{run.errorMessage}</p> : null}
                  <dl>
                    <div><dt>Sources</dt><dd>{run.rawItemsCount}</dd></div>
                    <div><dt>Claims</dt><dd>{run.claimsCount}</dd></div>
                    <div><dt>Evidence</dt><dd>{run.evidenceCount}</dd></div>
                    <div><dt>Graph</dt><dd>{run.graphNodesCount} nodes</dd></div>
                  </dl>
                </div>
                <Link className="history-open" href={`/topic-runs/${run.id}`} aria-label={`Open analysis for ${run.topic}`}>→</Link>
              </article>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}
