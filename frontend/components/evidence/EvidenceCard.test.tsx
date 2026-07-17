import { render, screen } from "@testing-library/react";
import { EvidenceCard } from "./EvidenceCard";
import type { Evidence } from "@/types/evidence";

const evidence: Evidence = {
  id: "evidence-1",
  claimId: "claim-1",
  sourceId: "source-1",
  rawItemId: "raw-1",
  url: "https://example.invalid/source",
  evidenceText: "A forum post mentions deployment failures.",
  supportType: "mentions",
  sourceReliabilityScore: 35,
  extractedAt: "2026-01-01T00:00:00Z",
  source: {
    id: "source-1",
    name: "Developer Forum",
    sourceType: "forum",
    reliabilityScore: 35
  }
};

describe("EvidenceCard", () => {
  it("does not relabel mentions as support", () => {
    render(<EvidenceCard evidence={evidence} />);

    expect(screen.getByText("Mentions")).toBeInTheDocument();
    expect(screen.queryByText("Supports")).not.toBeInTheDocument();
    expect(screen.getByText(/Developer Forum/)).toBeInTheDocument();
  });
});

