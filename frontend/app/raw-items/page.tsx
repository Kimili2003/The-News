"use client";

import { useEffect, useMemo, useState } from "react";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { fetchSources, getRawItems } from "@/lib/api/raw-items";
import { SOURCE_TYPE_VALUES, type SourceType } from "@/types/common";
import {
  DATA_ORIGIN_VALUES,
  RAW_ITEM_REVIEW_STATUS_VALUES,
  type DataOrigin,
  type PipelineRun,
  type RawItem,
  type RawItemFilters,
  type RawItemReviewStatus
} from "@/types/raw-item";

type RawItemsState = {
  items: RawItem[];
  total: number;
};

function formatDate(value?: string | null) {
  if (!value) return "No date";
  return new Intl.DateTimeFormat("en", { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
}

function label(value: string) {
  return value.replaceAll("_", " ");
}

export default function RawItemsPage() {
  const [filters, setFilters] = useState<RawItemFilters>({ dataOrigin: "real_ingestion", limit: 20, offset: 0 });
  const [data, setData] = useState<RawItemsState | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [limitPerSource, setLimitPerSource] = useState(3);
  const [fetching, setFetching] = useState(false);
  const [fetchError, setFetchError] = useState<string | null>(null);
  const [lastRun, setLastRun] = useState<PipelineRun | null>(null);
  const filterKey = useMemo(() => JSON.stringify(filters), [filters]);

  function load() {
    setLoading(true);
    setError(null);
    getRawItems(filters)
      .then((response) => setData({ items: response.items, total: response.total }))
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }

  useEffect(load, [filterKey]);

  function runFetch(dryRun = false) {
    setFetching(true);
    setFetchError(null);
    fetchSources({ limitPerSource, dryRun })
      .then((response) => {
        setLastRun(response.pipelineRun);
        if (!dryRun) load();
      })
      .catch((err: Error) => setFetchError(err.message))
      .finally(() => setFetching(false));
  }

  const failedSteps = lastRun?.steps.filter((step) => step.status === "failed").slice(0, 3) ?? [];

  return (
    <div className="page-stack">
      <section className="page-header">
        <div>
          <h1>Raw Items</h1>
          <p>Review fetched source records before they become event candidates, claims, or approved evidence.</p>
        </div>
        <div className="metric-grid compact-metrics" aria-label="Raw item totals">
          <div>
            <dt>Total</dt>
            <dd>{data?.total ?? 0}</dd>
          </div>
        </div>
      </section>

      <form className="filter-bar raw-filter-bar" aria-label="Raw item filters">
        <label>
          Data Origin
          <select
            data-testid="raw-items-data-origin-filter"
            value={filters.dataOrigin ?? ""}
            onChange={(event) => setFilters((current) => ({ ...current, dataOrigin: (event.target.value || undefined) as DataOrigin | undefined }))}
          >
            <option value="">All</option>
            {DATA_ORIGIN_VALUES.map((origin) => (
              <option key={origin} value={origin}>
                {label(origin)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Review Status
          <select
            data-testid="raw-items-review-status-filter"
            value={filters.reviewStatus ?? ""}
            onChange={(event) => setFilters((current) => ({ ...current, reviewStatus: (event.target.value || undefined) as RawItemReviewStatus | undefined }))}
          >
            <option value="">All</option>
            {RAW_ITEM_REVIEW_STATUS_VALUES.map((status) => (
              <option key={status} value={status}>
                {label(status)}
              </option>
            ))}
          </select>
        </label>
        <label>
          Source Type
          <select
            data-testid="raw-items-source-type-filter"
            value={filters.sourceType ?? ""}
            onChange={(event) => setFilters((current) => ({ ...current, sourceType: (event.target.value || undefined) as SourceType | undefined }))}
          >
            <option value="">All</option>
            {SOURCE_TYPE_VALUES.map((sourceType) => (
              <option key={sourceType} value={sourceType}>
                {sourceType}
              </option>
            ))}
          </select>
        </label>
      </form>

      <section className="section-band">
        <div className="raw-fetch-toolbar">
          <label>
            Limit per source
            <input
              data-testid="raw-items-fetch-limit"
              min="1"
              max="50"
              type="number"
              value={limitPerSource}
              onChange={(event) => setLimitPerSource(Math.max(1, Math.min(50, Number(event.target.value) || 1)))}
            />
          </label>
          <button data-testid="raw-items-fetch-button" disabled={fetching} type="button" onClick={() => runFetch(false)}>
            {fetching ? "Fetching..." : "Fetch Sources"}
          </button>
          <button data-testid="raw-items-dry-run-button" disabled={fetching} type="button" onClick={() => runFetch(true)}>
            Dry Run
          </button>
        </div>
        {fetchError ? <ErrorState message={fetchError} onRetry={() => runFetch(false)} /> : null}
        {lastRun ? (
          <div className="pipeline-run-summary" data-testid="raw-items-fetch-summary">
            <div>
              <dt>Status</dt>
              <dd>{lastRun.status}</dd>
            </div>
            <div>
              <dt>Sources</dt>
              <dd>{lastRun.sourceCount}</dd>
            </div>
            <div>
              <dt>Fetched</dt>
              <dd>{lastRun.fetchedCount}</dd>
            </div>
            <div>
              <dt>Inserted</dt>
              <dd>{lastRun.insertedCount}</dd>
            </div>
            <div>
              <dt>Duplicates</dt>
              <dd>{lastRun.duplicateCount}</dd>
            </div>
            <div>
              <dt>Failed</dt>
              <dd>{lastRun.failedCount}</dd>
            </div>
          </div>
        ) : null}
        {failedSteps.length ? (
          <ul className="reason-list">
            {failedSteps.map((step) => (
              <li key={step.id}>
                {step.stepName}: {step.message}
              </li>
            ))}
          </ul>
        ) : null}
      </section>

      {loading ? <LoadingState message="Loading raw items..." /> : null}
      {error ? <ErrorState message={error} onRetry={load} /> : null}
      {!loading && !error && data?.items.length === 0 ? <EmptyState message="No raw items found." /> : null}

      {!loading && !error && data ? (
        <section className="section-band">
          <div className="raw-item-list">
            {data.items.map((item) => (
              <article className="raw-item-card" key={item.id}>
                <div className="event-card-top">
                  <div className="badge-row">
                    <span className={`badge source-${item.sourceType}`}>{item.sourceType}</span>
                    <span className="badge raw-origin">{label(item.dataOrigin)}</span>
                    <span className="badge raw-review">{label(item.reviewStatus)}</span>
                  </div>
                  <time className="muted" dateTime={item.fetchedAt}>
                    {formatDate(item.fetchedAt)}
                  </time>
                </div>
                <h2>
                  <a href={item.url} target="_blank" rel="noreferrer">
                    {item.title}
                  </a>
                </h2>
                {item.snippet ? <p>{item.snippet}</p> : null}
                <dl className="raw-item-meta">
                  <div>
                    <dt>Source</dt>
                    <dd>{item.source.name}</dd>
                  </div>
                  <div>
                    <dt>Published</dt>
                    <dd>{formatDate(item.publishedAt)}</dd>
                  </div>
                  <div>
                    <dt>Duplicates</dt>
                    <dd>{item.adminMetadata?.duplicateCandidateCount ?? 0}</dd>
                  </div>
                </dl>
              </article>
            ))}
          </div>
        </section>
      ) : null}
    </div>
  );
}
