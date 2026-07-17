import { render, screen } from "@testing-library/react";
import { EventCard } from "./EventCard";
import type { EventSummary } from "@/types/event";

const event: EventSummary = {
  id: "evt-1",
  title: "AI policy update",
  summary: "A policy event with evidence-backed claims.",
  category: "policy",
  status: "disputed",
  importanceScore: 70,
  confidenceScore: 61,
  signalScore: 88,
  firstSeenAt: "2026-01-01T00:00:00Z",
  lastUpdatedAt: "2026-01-02T00:00:00Z",
  claimCount: 4,
  evidenceCount: 8,
  sourceCount: 3,
  disputedClaimCount: 2
};

describe("EventCard", () => {
  it("renders evidence intelligence metrics instead of article metadata", () => {
    render(<EventCard event={event} />);

    expect(screen.getByText("AI policy update")).toBeInTheDocument();
    expect(screen.getByText("Confidence Score")).toBeInTheDocument();
    expect(screen.getByText("Signal Score")).toBeInTheDocument();
    expect(screen.getAllByText("Disputed").length).toBeGreaterThan(0);
    expect(screen.getByText("2")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "AI policy update" })).toHaveAttribute("href", "/events/evt-1");
  });
});
