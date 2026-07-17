import { render, screen } from "@testing-library/react";
import PersonalizedPage from "./page";
import { getPersonalizedBrief, getWatchlists } from "@/lib/api/personalization";

vi.mock("@/lib/api/personalization", () => ({
  getWatchlists: vi.fn(),
  getPersonalizedBrief: vi.fn()
}));

describe("PersonalizedPage", () => {
  beforeEach(() => {
    vi.mocked(getWatchlists).mockResolvedValue({
      items: [
        {
          id: "wl-1",
          userId: "user-1",
          name: "NVIDIA",
          description: null,
          createdAt: "2026-06-05T00:00:00Z",
          updatedAt: "2026-06-05T00:00:00Z",
          itemCount: 1
        }
      ],
      total: 1
    });
    vi.mocked(getPersonalizedBrief).mockResolvedValue({
      watchlistId: "wl-1",
      generatedAt: "2026-06-05T00:00:00Z",
      limitations: ["Personalization changes ranking, not evidence status."],
      filtersApplied: {},
      sections: {
        confirmedEvents: [
          {
            id: "evt-1",
            title: "Confirmed NVIDIA release",
            summary: "Official source confirms the release.",
            status: "confirmed",
            confidenceScore: 92,
            signalScore: 45,
            matchReasons: ["Event is linked to entity NVIDIA."],
            evidenceStatusNote: "Personalization changes ranking, not evidence status."
          }
        ],
        risingSignals: [
          {
            id: "evt-2",
            title: "High signal rumor",
            summary: "Community discussion is rising.",
            status: "weak_signal",
            confidenceScore: 20,
            signalScore: 88,
            warning: "High signal does not mean confirmed.",
            matchReasons: ["Event is linked to entity NVIDIA."]
          }
        ],
        disputedClaims: [
          {
            id: "clm-1",
            eventId: "evt-2",
            text: "NVIDIA already cancelled the allocation program.",
            claimType: "disputed_claim",
            status: "disputed",
            confidenceScore: 30,
            evidenceCount: 1,
            contradictionCount: 1,
            warning: "Following this entity does not resolve the dispute or upgrade confidence.",
            matchReasons: ["Claim is linked to entity NVIDIA."]
          }
        ],
        developingEvents: [],
        evidenceGaps: [
          {
            id: "gap-1",
            claimId: "clm-2",
            description: "Official NVIDIA confirmation is missing.",
            severity: "blocking",
            status: "open",
            matchReasons: ["Claim is linked to entity NVIDIA."]
          }
        ],
        entityUpdates: [],
        sourceUpdates: [],
        askSuggestions: [{ question: "What evidence supports this claim?", claimId: "clm-1", watchlistId: "wl-1" }]
      }
    });
  });

  it("renders separated personalized brief sections and safety warnings", async () => {
    render(<PersonalizedPage />);

    expect(await screen.findByText("Confirmed NVIDIA release")).toBeInTheDocument();
    expect(await screen.findByText("High signal rumor")).toBeInTheDocument();
    expect(screen.getAllByText("High signal does not mean confirmed.").length).toBeGreaterThan(0);
    expect(screen.getByText("NVIDIA already cancelled the allocation program.")).toBeInTheDocument();
    expect(screen.getByText("Official NVIDIA confirmation is missing.")).toBeInTheDocument();
    expect(screen.getAllByText("Personalization changes ranking, not evidence status.").length).toBeGreaterThan(0);
    expect(screen.getByText("What evidence supports this claim?")).toBeInTheDocument();
  });
});
