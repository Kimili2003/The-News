import { render, screen } from "@testing-library/react";
import { ClaimCard } from "./ClaimCard";
import type { Claim } from "@/types/claim";

const baseClaim: Claim = {
  id: "claim-1",
  eventId: "event-1",
  text: "Developers are discussing deployment failures.",
  claimType: "community_signal",
  status: "unverified",
  confidenceScore: 22,
  evidenceCount: 1,
  contradictionCount: 0,
  createdAt: "2026-01-01T00:00:00Z",
  updatedAt: "2026-01-01T00:00:00Z"
};

describe("ClaimCard", () => {
  it("marks community signals as not confirmed facts", () => {
    render(<ClaimCard claim={baseClaim} />);

    expect(screen.getByText("Community Signal")).toBeInTheDocument();
    expect(screen.getByText("Community signal — not confirmed fact.")).toBeInTheDocument();
    expect(screen.getByText("unverified")).toBeInTheDocument();
  });
});

