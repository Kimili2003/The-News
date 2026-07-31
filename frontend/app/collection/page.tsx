"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { getEvents } from "@/lib/api/events";
import type { EventSummary } from "@/types/event";

type CollectionFilter = "all" | "confirmed" | "developing" | "disputed";

const FILTERS: Array<{ value: CollectionFilter; label: string }> = [
  { value: "all", label: "All intelligence" },
  { value: "confirmed", label: "Confirmed" },
  { value: "developing", label: "Developing" },
  { value: "disputed", label: "Disputed" }
];
const COLLECTION_PAGE_SIZE = 24;

function matchesFilter(event: EventSummary, filter: CollectionFilter) {
  if (filter === "all") return true;
  if (filter === "confirmed") return event.status === "confirmed";
  if (filter === "disputed") return event.status === "disputed" || event.disputedClaimCount > 0;
  return event.status === "developing" || event.status === "reported" || event.status === "weak_signal";
}

function formatDate(value?: string | null) {
  if (!value) return "Date unavailable";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Date unavailable";
  return new Intl.DateTimeFormat("en", { month: "short", day: "numeric", year: "numeric" }).format(date);
}

function validDateTime(value?: string | null) {
  return value && !Number.isNaN(Date.parse(value)) ? value : undefined;
}

export default function CollectionPage() {
  const [events, setEvents] = useState<EventSummary[] | null>(null);
  const [total, setTotal] = useState(0);
  const [filter, setFilter] = useState<CollectionFilter>("all");
  const [query, setQuery] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [visibleLimit, setVisibleLimit] = useState(COLLECTION_PAGE_SIZE);

  function load() {
    setError(null);
    setEvents(null);
    setVisibleLimit(COLLECTION_PAGE_SIZE);
    getEvents({ limit: 100, offset: 0 })
      .then((response) => {
        setEvents(response.items);
        setTotal(response.total);
      })
      .catch((reason: Error) => setError(reason.message));
  }

  useEffect(load, []);

  const visible = useMemo(() => {
    const needle = query.trim().toLocaleLowerCase();
    return (events ?? []).filter((event) => {
      if (!matchesFilter(event, filter)) return false;
      if (!needle) return true;
      return `${event.title} ${event.summary ?? ""} ${event.category ?? ""}`.toLocaleLowerCase().includes(needle);
    });
  }, [events, filter, query]);
  const displayed = visible.slice(0, visibleLimit);

  useEffect(() => {
    setVisibleLimit(COLLECTION_PAGE_SIZE);
  }, [filter, query]);

  const confirmedCount = events?.filter((event) => event.status === "confirmed").length ?? 0;
  const evidenceCount = events?.reduce((sum, event) => sum + event.evidenceCount, 0) ?? 0;
  const disputedCount = events?.filter((event) => event.status === "disputed" || event.disputedClaimCount > 0).length ?? 0;

  return (
    <div className="collection-page" aria-busy={events === null && !error}>
      <section className="page-intro">
        <div>
          <span className="eyebrow">Collection</span>
          <h1>Your evidence library.</h1>
          <p>Browse the events and findings created by analysis runs. Confidence, signals, and disputes stay visibly separate.</p>
        </div>
        <Link className="primary-button" href="/workspace">New analysis</Link>
      </section>

      <section className="collection-overview" aria-label="Collection summary">
        <div><strong>{events === null ? "—" : total}</strong><span>Intelligence records</span></div>
        <div><strong>{events === null ? "—" : confirmedCount}</strong><span>Confirmed in view</span></div>
        <div><strong>{events === null ? "—" : evidenceCount}</strong><span>Evidence links in view</span></div>
        <div><strong>{events === null ? "—" : disputedCount}</strong><span>Disputed in view</span></div>
      </section>

      <section className="collection-toolbar" aria-label="Collection controls">
        <div className="segmented-control" role="group" aria-label="Filter by confidence status">
          {FILTERS.map((item) => (
            <button
              aria-pressed={filter === item.value}
              className={filter === item.value ? "is-active" : ""}
              key={item.value}
              onClick={() => setFilter(item.value)}
              type="button"
            >
              {item.label}
            </button>
          ))}
        </div>
        <label className="search-field">
          <span className="sr-only">Search collection</span>
          <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search the collection…" type="search" />
        </label>
      </section>

      {error ? <ErrorState message={error} onRetry={load} /> : null}
      {!error && events === null ? <LoadingState message="Opening your evidence collection…" /> : null}
      {!error && events && visible.length === 0 ? (
        <EmptyState message={events.length ? "No records match this view." : "Your collection is empty. Run an analysis to create the first evidence record."} />
      ) : null}
      {!error && events ? (
        <p className="collection-result-status" role="status" aria-live="polite">
          Showing {displayed.length} of {visible.length} matching{" "}
          {visible.length === 1 ? "record" : "records"} ({events.length} loaded, {total} total).
        </p>
      ) : null}

      {!error && visible.length ? (
        <>
          <div className="collection-grid">
            {displayed.map((event) => (
            <article className="collection-card" key={event.id}>
              <header>
                <span className={`collection-status status-${event.status}`}>{event.status.replaceAll("_", " ")}</span>
                <time dateTime={validDateTime(event.lastUpdatedAt)}>{formatDate(event.lastUpdatedAt)}</time>
              </header>
              <div>
                <span className="collection-category">{event.category ?? "General"}</span>
                <h2><Link href={`/events/${event.id}`}>{event.title}</Link></h2>
                <p>{event.summary ?? "Open this record to inspect its claims and supporting evidence."}</p>
              </div>
              <dl>
                <div><dt>Confidence</dt><dd>{Math.round(event.confidenceScore)}<small>/100</small></dd></div>
                <div><dt>Signal</dt><dd>{Math.round(event.signalScore)}<small>/100</small></dd></div>
                <div><dt>Evidence</dt><dd>{event.evidenceCount}</dd></div>
              </dl>
              <footer>
                <span>{event.sourceCount} sources · {event.claimCount} claims</span>
                <Link href={`/events/${event.id}`}>Inspect evidence <span aria-hidden="true">→</span></Link>
              </footer>
            </article>
            ))}
          </div>
          {displayed.length < visible.length ? (
            <button
              className="secondary-button collection-load-more"
              onClick={() => setVisibleLimit((limit) => limit + COLLECTION_PAGE_SIZE)}
              type="button"
            >
              Show {Math.min(COLLECTION_PAGE_SIZE, visible.length - displayed.length)} more
            </button>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
