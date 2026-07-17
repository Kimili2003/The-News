import Link from "next/link";
import { EventScorePanel } from "@/components/events/EventScorePanel";
import { EventStatusBadge } from "@/components/events/EventStatusBadge";
import { WatchlistMatchReason } from "./WatchlistMatchReason";
import type { PersonalizedEvent } from "@/types/personalization";

export function PersonalizedEventCard({ event }: { event: PersonalizedEvent }) {
  return (
    <article className="event-card personalized-card">
      <div className="event-card-top">
        <EventStatusBadge status={event.status} />
        {event.warning ? <span className="warning-note">{event.warning}</span> : null}
      </div>
      <h3>
        <Link href={`/events/${event.id}`}>{event.title}</Link>
      </h3>
      <p>{event.summary ?? "No event summary available."}</p>
      <EventScorePanel confidenceScore={event.confidenceScore} signalScore={event.signalScore} />
      <WatchlistMatchReason reasons={event.matchReasons} />
      <small className="muted">{event.evidenceStatusNote ?? "Personalization changes ranking, not evidence status."}</small>
    </article>
  );
}
