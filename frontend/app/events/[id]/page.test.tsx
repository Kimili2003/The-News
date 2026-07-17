import { render, screen, waitFor } from "@testing-library/react";
import EventDetailPage from "./page";
import { getEventById, getEventClaims, getEventEvidence, getEventTimeline, getRelatedEvents } from "@/lib/api/events";
import type { Claim } from "@/types/claim";
import type { EventDetail } from "@/types/event";
import type { Evidence } from "@/types/evidence";
import type { TimelineItem } from "@/types/timeline";

vi.mock("next/navigation", () => ({
  useParams: () => ({ id: "evt-1" })
}));

vi.mock("@/lib/api/events", () => ({
  getEventById: vi.fn(),
  getEventClaims: vi.fn(),
  getEventEvidence: vi.fn(),
  getEventTimeline: vi.fn(),
  getRelatedEvents: vi.fn()
}));

const event: EventDetail = {
  id: "evt-1",
  title: "AI model release",
  summary: "Evidence-backed release event.",
  category: "ai",
  status: "confirmed",
  importanceScore: 80,
  confidenceScore: 90,
  signalScore: 40,
  firstSeenAt: "2026-01-01T00:00:00Z",
  lastUpdatedAt: "2026-01-02T00:00:00Z",
  createdAt: "2026-01-01T00:00:00Z",
  updatedAt: "2026-01-02T00:00:00Z",
  entities: [{ id: "ent-1", name: "Official AI Lab", entityType: "company", role: "issuer" }],
  sourceSummary: {
    official: 1,
    government: 0,
    company: 0,
    academic: 0,
    news: 0,
    forum: 1,
    social: 0,
    github: 0,
    database: 0
  }
};

const claims: Claim[] = [
  {
    id: "claim-1",
    eventId: "evt-1",
    text: "Official AI Lab released a new model.",
    claimType: "verified_fact",
    status: "confirmed",
    confidenceScore: 94,
    evidenceCount: 1,
    contradictionCount: 0,
    createdAt: "2026-01-01T00:00:00Z",
    updatedAt: "2026-01-01T00:00:00Z"
  },
  {
    id: "claim-2",
    eventId: "evt-1",
    text: "Developers are discussing rollout issues.",
    claimType: "community_signal",
    status: "unverified",
    confidenceScore: 20,
    evidenceCount: 1,
    contradictionCount: 0,
    createdAt: "2026-01-01T00:00:00Z",
    updatedAt: "2026-01-01T00:00:00Z"
  },
  {
    id: "claim-3",
    eventId: "evt-1",
    text: "A rollout issue is disputed by sources.",
    claimType: "disputed_claim",
    status: "contradicted",
    confidenceScore: 42,
    evidenceCount: 2,
    contradictionCount: 1,
    createdAt: "2026-01-01T00:00:00Z",
    updatedAt: "2026-01-01T00:00:00Z"
  }
];

const evidence: Evidence[] = [
  {
    id: "evidence-1",
    claimId: "claim-2",
    sourceId: "source-1",
    rawItemId: "raw-1",
    url: "https://example.invalid/forum",
    evidenceText: "Forum users mention rollout issues.",
    supportType: "mentions",
    sourceReliabilityScore: 35,
    extractedAt: "2026-01-01T00:00:00Z",
    source: { id: "source-1", name: "Developer Forum", sourceType: "forum", reliabilityScore: 35 }
  }
];

const timeline: TimelineItem[] = [
  {
    id: "late",
    eventId: "evt-1",
    happenedAt: "2026-01-02T00:00:00Z",
    description: "Second update.",
    sourceId: "source-2",
    rawItemId: null,
    confidenceScore: 60,
    createdAt: "2026-01-02T00:00:00Z"
  },
  {
    id: "early",
    eventId: "evt-1",
    happenedAt: "2026-01-01T00:00:00Z",
    description: "First update.",
    sourceId: "source-1",
    rawItemId: null,
    confidenceScore: 90,
    createdAt: "2026-01-01T00:00:00Z"
  }
];

describe("EventDetailPage", () => {
  beforeEach(() => {
    vi.mocked(getEventById).mockResolvedValue(event);
    vi.mocked(getEventClaims).mockResolvedValue({ eventId: "evt-1", items: claims });
    vi.mocked(getEventEvidence).mockResolvedValue({ eventId: "evt-1", items: evidence });
    vi.mocked(getEventTimeline).mockResolvedValue({ eventId: "evt-1", items: timeline });
    vi.mocked(getRelatedEvents).mockResolvedValue({ eventId: "evt-1", items: [] });
  });

  afterEach(() => {
    vi.clearAllMocks();
  });

  it("renders event summary, separate scores, grouped claims, evidence, timeline, and related empty state", async () => {
    render(<EventDetailPage />);

    expect(await screen.findByText("AI model release")).toBeInTheDocument();
    expect(screen.getAllByText("Confidence Score").length).toBeGreaterThan(0);
    expect(screen.getByText("Signal Score")).toBeInTheDocument();
    expect(screen.getByText("Verified Facts")).toBeInTheDocument();
    expect(screen.getByText("Community Signals")).toBeInTheDocument();
    expect(screen.getAllByText(/not confirmed fact/i).length).toBeGreaterThan(0);
    expect(screen.getByText("contradicted")).toBeInTheDocument();
    expect(screen.getByText("Mentions")).toBeInTheDocument();
    expect(screen.queryByText("Supports")).not.toBeInTheDocument();
    expect(screen.getByText("No related events found.")).toBeInTheDocument();

    await waitFor(() => {
      const first = screen.getByText("First update.");
      const second = screen.getByText("Second update.");
      expect(first.compareDocumentPosition(second) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    });
  });
});

