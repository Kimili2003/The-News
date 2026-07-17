import { EmptyState } from "@/components/common/EmptyState";
import type { TimelineItem } from "@/types/timeline";

export function EventTimeline({ items }: { items: TimelineItem[] }) {
  if (items.length === 0) return <EmptyState message="No timeline items found." />;
  const ordered = [...items].sort((a, b) => String(a.happenedAt ?? "").localeCompare(String(b.happenedAt ?? "")));

  return (
    <ol className="timeline-list">
      {ordered.map((item) => (
        <li key={item.id}>
          <time>{item.happenedAt ? new Date(item.happenedAt).toLocaleDateString() : "Date unknown"}</time>
          <p>{item.description}</p>
          <span>Confidence Score {Math.round(item.confidenceScore)}</span>
          {item.sourceId ? <span>Source ID {item.sourceId}</span> : null}
        </li>
      ))}
    </ol>
  );
}

