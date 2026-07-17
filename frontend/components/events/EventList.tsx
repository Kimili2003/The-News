import { EmptyState } from "@/components/common/EmptyState";
import { EventCard } from "./EventCard";
import type { EventSummary } from "@/types/event";

export function EventList({ events }: { events: EventSummary[] }) {
  if (events.length === 0) {
    return <EmptyState message="No evidence-backed events found." />;
  }

  return (
    <div className="event-list">
      {events.map((event) => (
        <EventCard key={event.id} event={event} />
      ))}
    </div>
  );
}

