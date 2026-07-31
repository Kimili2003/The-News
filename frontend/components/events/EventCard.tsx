import Link from "next/link";
import { EventScorePanel } from "./EventScorePanel";
import { EventStatusBadge } from "./EventStatusBadge";
import type { EventSummary } from "@/types/event";

export function EventCard({ event }: { event: EventSummary }) {
  return (
    <article className="event-card">
      <div className="event-card-top">
        <EventStatusBadge status={event.status} />
        <span className="muted">{event.category ?? "uncategorized"}</span>
      </div>
      <h3>
        <Link href={`/events/${event.id}`}>{event.title}</Link>
      </h3>
      <p>{event.summary ?? "No event summary available."}</p>
      <EventScorePanel confidenceScore={event.confidenceScore} signalScore={event.signalScore} />
      <dl className="metric-grid">
        <div>
          <dt>Claims</dt>
          <dd>{event.claimCount}</dd>
        </div>
        <div>
          <dt>Evidence</dt>
          <dd>{event.evidenceCount}</dd>
        </div>
        <div>
          <dt>Sources</dt>
          <dd>{event.sourceCount}</dd>
        </div>
        <div>
          <dt>Disputed</dt>
          <dd>{event.disputedClaimCount}</dd>
        </div>
      </dl>
      <div className="event-card-footer">
        <span>Last updated {formatDate(event.lastUpdatedAt)}</span>
        <Link className="text-button" href={`/events/${event.id}`}>
          View evidence
        </Link>
      </div>
    </article>
  );
}

function formatDate(value?: string | null) {
  if (!value) return "unknown";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "unknown";
  return new Intl.DateTimeFormat("en", { month: "short", day: "numeric", year: "numeric" }).format(date);
}
