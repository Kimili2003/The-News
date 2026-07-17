import type { EventStatus } from "@/types/common";

const LABELS: Record<EventStatus, string> = {
  weak_signal: "Weak Signal",
  reported: "Reported",
  confirmed: "Confirmed",
  disputed: "Disputed",
  debunked: "Debunked",
  resolved: "Resolved",
  developing: "Developing"
};

export function EventStatusBadge({ status }: { status: EventStatus }) {
  return <span className={`badge status-${status}`}>{LABELS[status]}</span>;
}

