"use client";

import { useEffect, useMemo, useState } from "react";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { EventList } from "@/components/events/EventList";
import { getEvents, type EventFilters } from "@/lib/api/events";
import type { EventStatus, SourceType } from "@/types/common";
import { EVENT_STATUS_VALUES, SOURCE_TYPE_VALUES } from "@/types/common";
import type { EventSummary } from "@/types/event";

type DashboardState = {
  events: EventSummary[];
  total: number;
};

export default function DashboardPage() {
  const [filters, setFilters] = useState<EventFilters>({ limit: 20, offset: 0 });
  const [data, setData] = useState<DashboardState | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const filterKey = useMemo(() => JSON.stringify(filters), [filters]);

  function load() {
    setLoading(true);
    setError(null);
    getEvents(filters)
      .then((response) => setData({ events: response.items, total: response.total }))
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }

  useEffect(load, [filterKey]);

  const confirmedEvents = data?.events.filter((event) => event.status === "confirmed") ?? [];
  const risingSignals = data?.events.filter((event) => event.signalScore >= 50 || event.status === "weak_signal") ?? [];
  const disputedClaims = data?.events.filter((event) => event.disputedClaimCount > 0 || event.status === "disputed") ?? [];
  const developingEvents = data?.events.filter((event) => event.status === "developing" || event.status === "reported") ?? [];

  return (
    <div className="page-stack">
      <section className="page-header">
        <div>
          <h1>Evidence Brief</h1>
          <p>Track events by claims, evidence, confidence, signal strength, and disputes.</p>
        </div>
      </section>

      <form className="filter-bar" aria-label="Dashboard filters">
        <label>
          Status
          <select
            data-testid="dashboard-status-filter"
            value={filters.status ?? ""}
            onChange={(event) => setFilters((current) => ({ ...current, status: (event.target.value || undefined) as EventStatus | undefined }))}
          >
            <option value="">All</option>
            {EVENT_STATUS_VALUES.map((status) => (
              <option key={status} value={status}>
                {status.replace("_", " ")}
              </option>
            ))}
          </select>
        </label>
        <label>
          Min Confidence
          <input
            data-testid="dashboard-min-confidence-filter"
            min="0"
            max="100"
            type="number"
            value={filters.minConfidence ?? ""}
            onChange={(event) => setFilters((current) => ({ ...current, minConfidence: event.target.value ? Number(event.target.value) : undefined }))}
          />
        </label>
        <label>
          Min Signal
          <input
            data-testid="dashboard-min-signal-filter"
            min="0"
            max="100"
            type="number"
            value={filters.minSignal ?? ""}
            onChange={(event) => setFilters((current) => ({ ...current, minSignal: event.target.value ? Number(event.target.value) : undefined }))}
          />
        </label>
        <label>
          Category
          <input
            data-testid="dashboard-category-filter"
            value={filters.category ?? ""}
            onChange={(event) => setFilters((current) => ({ ...current, category: event.target.value || undefined }))}
            placeholder="ai, policy, robotics"
          />
        </label>
        <label>
          Source Type
          <select
            data-testid="dashboard-source-type-filter"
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

      {loading ? <LoadingState message="Loading evidence brief..." /> : null}
      {error ? <ErrorState message={error} onRetry={load} /> : null}
      {!loading && !error && data?.events.length === 0 ? <EmptyState message="No evidence-backed events found." /> : null}

      {!loading && !error && data ? (
        <div className="dashboard-grid">
          <section className="section-band">
            <h2>Confirmed Events</h2>
            <EventList events={confirmedEvents} />
          </section>
          <section className="section-band">
            <h2>Rising Signals</h2>
            <EventList events={risingSignals} />
          </section>
          <section className="section-band">
            <h2>Disputed Claims</h2>
            <EventList events={disputedClaims} />
          </section>
          <section className="section-band">
            <h2>Developing Events</h2>
            <EventList events={developingEvents} />
          </section>
        </div>
      ) : null}
    </div>
  );
}
