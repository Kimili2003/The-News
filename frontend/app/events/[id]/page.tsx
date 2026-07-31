"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { ClaimList } from "@/components/claims/ClaimList";
import { EvidenceList } from "@/components/evidence/EvidenceList";
import { EventScorePanel } from "@/components/events/EventScorePanel";
import { EventSourceSummary } from "@/components/events/EventSourceSummary";
import { EventStatusBadge } from "@/components/events/EventStatusBadge";
import { EventTimeline } from "@/components/events/EventTimeline";
import { RelatedEvents } from "@/components/events/RelatedEvents";
import { getEventById, getEventClaims, getEventEvidence, getEventTimeline, getRelatedEvents } from "@/lib/api/events";
import type { Claim } from "@/types/claim";
import type { EventDetail, RelatedEvent } from "@/types/event";
import type { Evidence } from "@/types/evidence";
import type { TimelineItem } from "@/types/timeline";

type Resource<T> = {
  loading: boolean;
  error: string | null;
  data: T | null;
};

const emptyResource = <T,>(): Resource<T> => ({ loading: true, error: null, data: null });

export default function EventDetailPage() {
  const params = useParams<{ id: string }>();
  const eventId = params.id;
  const [event, setEvent] = useState<Resource<EventDetail>>(emptyResource);
  const [claims, setClaims] = useState<Resource<Claim[]>>(emptyResource);
  const [evidence, setEvidence] = useState<Resource<Evidence[]>>(emptyResource);
  const [timeline, setTimeline] = useState<Resource<TimelineItem[]>>(emptyResource);
  const [related, setRelated] = useState<Resource<RelatedEvent[]>>(emptyResource);

  const loaders = useMemo(
    () => ({
      event: () => loadResource(setEvent, () => getEventById(eventId)),
      claims: () => loadResource(setClaims, () => getEventClaims(eventId).then((response) => response.items)),
      evidence: () => loadResource(setEvidence, () => getEventEvidence(eventId).then((response) => response.items)),
      timeline: () => loadResource(setTimeline, () => getEventTimeline(eventId).then((response) => response.items)),
      related: () => loadResource(setRelated, () => getRelatedEvents(eventId).then((response) => response.items))
    }),
    [eventId]
  );

  useEffect(() => {
    loaders.event();
    loaders.claims();
    loaders.evidence();
    loaders.timeline();
    loaders.related();
  }, [loaders]);

  return (
    <div className="page-stack">
      {event.loading ? <LoadingState message="Loading event detail..." /> : null}
      {event.error ? <ErrorState message={event.error} onRetry={loaders.event} /> : null}
      {!event.loading && !event.error && !event.data ? <EmptyState message="Event not found." /> : null}

      {event.data ? (
        <>
          <section className="event-hero">
            <div>
              <EventStatusBadge status={event.data.status} />
              <h1>{event.data.title}</h1>
              <p>{event.data.summary ?? "No executive summary available."}</p>
              <div className="muted">
                <span>{event.data.category ?? "uncategorized"}</span>
                <span>Last updated {formatDate(event.data.lastUpdatedAt)}</span>
              </div>
            </div>
            <EventScorePanel confidenceScore={event.data.confidenceScore} signalScore={event.data.signalScore} />
          </section>

          <section className="section-band">
            <h2>Executive Summary</h2>
            <p>{event.data.summary ?? "No summary has been written for this event."}</p>
            <p className="muted">
              Grounded GraphRAG questions are available from completed runs in{" "}
              <Link className="link-primary" href="/topic-runs">History</Link>,
              where answers remain scoped to stored evidence.
            </p>
          </section>

          <EventSourceSummary sourceSummary={event.data.sourceSummary} />
        </>
      ) : null}

      <section className="section-band">
        <h2>Claims</h2>
        {claims.loading ? <LoadingState message="Loading claims..." /> : null}
        {claims.error ? <ErrorState message={claims.error} onRetry={loaders.claims} /> : null}
        {claims.data ? <ClaimList claims={claims.data} /> : null}
      </section>

      <section className="section-band">
        <h2>Evidence Panel</h2>
        {evidence.loading ? <LoadingState message="Loading evidence..." /> : null}
        {evidence.error ? <ErrorState message={evidence.error} onRetry={loaders.evidence} /> : null}
        {evidence.data ? <EvidenceList evidence={evidence.data} /> : null}
      </section>

      <section className="section-band">
        <h2>Timeline</h2>
        {timeline.loading ? <LoadingState message="Loading timeline..." /> : null}
        {timeline.error ? <ErrorState message={timeline.error} onRetry={loaders.timeline} /> : null}
        {timeline.data ? <EventTimeline items={timeline.data} /> : null}
      </section>

      <section className="section-band">
        <h2>Related Events</h2>
        {related.loading ? <LoadingState message="Loading related events..." /> : null}
        {related.error ? <ErrorState message={related.error} onRetry={loaders.related} /> : null}
        {related.data ? <RelatedEvents items={related.data} /> : null}
      </section>
    </div>
  );
}

function loadResource<T>(setter: (value: Resource<T>) => void, loader: () => Promise<T>) {
  setter({ loading: true, error: null, data: null });
  loader()
    .then((data) => setter({ loading: false, error: null, data }))
    .catch((err: Error) => setter({ loading: false, error: err.message, data: null }));
}

function formatDate(value?: string | null) {
  if (!value) return "unknown";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "unknown";
  return new Intl.DateTimeFormat("en", { month: "short", day: "numeric", year: "numeric" }).format(date);
}
