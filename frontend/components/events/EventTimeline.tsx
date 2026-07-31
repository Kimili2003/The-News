import { EmptyState } from "@/components/common/EmptyState";
import type { TimelineItem } from "@/types/timeline";

export function EventTimeline({ items }: { items: TimelineItem[] }) {
  if (items.length === 0) return <EmptyState message="No timeline items found." />;
  const ordered = [...items].sort((a, b) => String(a.happenedAt ?? "").localeCompare(String(b.happenedAt ?? "")));

  return (
    <ol className="timeline-list">
      {ordered.map((item) => (
        <li key={item.id}>
          <time dateTime={validDateTime(item.happenedAt)}>
            {formatDate(item.happenedAt)}
          </time>
          <p>{item.description}</p>
          <span>Confidence Score {Math.round(item.confidenceScore)}</span>
          {item.sourceId ? <span>Source ID {item.sourceId}</span> : null}
        </li>
      ))}
    </ol>
  );
}

function validDateTime(value?: string | null) {
  if (!value || Number.isNaN(Date.parse(value))) return undefined;
  return value;
}

function formatDate(value?: string | null) {
  if (!value) return "Date unknown";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Date unknown" : date.toLocaleDateString();
}
