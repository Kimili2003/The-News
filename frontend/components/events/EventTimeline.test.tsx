import { render, screen } from "@testing-library/react";
import { EventTimeline } from "./EventTimeline";
import type { TimelineItem } from "@/types/timeline";

const items: TimelineItem[] = [
  {
    id: "late",
    eventId: "event-1",
    happenedAt: "2026-01-03T00:00:00Z",
    description: "Follow-up report.",
    sourceId: "source-2",
    rawItemId: null,
    confidenceScore: 60,
    createdAt: "2026-01-03T00:00:00Z"
  },
  {
    id: "early",
    eventId: "event-1",
    happenedAt: "2026-01-01T00:00:00Z",
    description: "Official publication.",
    sourceId: "source-1",
    rawItemId: null,
    confidenceScore: 90,
    createdAt: "2026-01-01T00:00:00Z"
  }
];

describe("EventTimeline", () => {
  it("renders timeline items in chronological order", () => {
    render(<EventTimeline items={items} />);
    const descriptions = screen.getAllByText(/Official publication.|Follow-up report./).map((node) => node.textContent);

    expect(descriptions).toEqual(["Official publication.", "Follow-up report."]);
  });
});

