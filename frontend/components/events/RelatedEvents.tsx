import Link from "next/link";
import { EmptyState } from "@/components/common/EmptyState";
import { EventScorePanel } from "./EventScorePanel";
import { EventStatusBadge } from "./EventStatusBadge";
import type { RelatedEvent } from "@/types/event";

export function RelatedEvents({ items }: { items: RelatedEvent[] }) {
  if (items.length === 0) return <EmptyState message="No related events found." />;
  return (
    <div className="related-list">
      {items.map((event) => (
        <article className="related-item" key={event.id}>
          <EventStatusBadge status={event.status} />
          <h3>
            <Link href={`/events/${event.id}`}>{event.title}</Link>
          </h3>
          <EventScorePanel confidenceScore={event.confidenceScore} signalScore={event.signalScore} />
          <p className="muted">
            Shared entities: {event.sharedEntities.map((entity) => entity.name).join(", ") || "none"}
          </p>
        </article>
      ))}
    </div>
  );
}

