import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import CollectionPage from "./page";
import { getEvents } from "@/lib/api/events";
import type { EventSummary } from "@/types/event";

vi.mock("@/lib/api/events", () => ({ getEvents: vi.fn() }));

const records: EventSummary[] = [
  {
    id: "confirmed",
    title: "A verified release",
    summary: "Backed by primary evidence.",
    category: "AI",
    status: "confirmed",
    importanceScore: 80,
    confidenceScore: 92,
    signalScore: 55,
    firstSeenAt: null,
    lastUpdatedAt: "2026-07-01T00:00:00Z",
    claimCount: 3,
    evidenceCount: 5,
    sourceCount: 2,
    disputedClaimCount: 0
  },
  {
    id: "reported",
    title: "A developing report",
    summary: "Still developing.",
    category: "Robotics",
    status: "reported",
    importanceScore: 60,
    confidenceScore: 46,
    signalScore: 74,
    firstSeenAt: null,
    lastUpdatedAt: "2026-07-02T00:00:00Z",
    claimCount: 1,
    evidenceCount: 2,
    sourceCount: 1,
    disputedClaimCount: 0
  }
];

describe("CollectionPage", () => {
  it("presents summary counts and filters records", async () => {
    vi.mocked(getEvents).mockResolvedValue({ items: records, total: 2, limit: 60, offset: 0 });
    render(<CollectionPage />);

    expect(await screen.findByText("A verified release")).toBeInTheDocument();
    expect(screen.getByText("7")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Developing" }));
    expect(screen.queryByText("A verified release")).not.toBeInTheDocument();
    expect(screen.getByText("A developing report")).toBeInTheDocument();
  });

  it("progressively reveals large collections while filtering all loaded records", async () => {
    const manyRecords = Array.from({ length: 30 }, (_, index): EventSummary => ({
      ...records[0],
      id: `record-${index}`,
      title: `Evidence record ${index + 1}`,
      summary: index === 29 ? "Unique deep-search phrase" : "Routine evidence."
    }));
    vi.mocked(getEvents).mockResolvedValue({
      items: manyRecords,
      total: 135,
      limit: 100,
      offset: 0
    });
    const user = userEvent.setup();
    render(<CollectionPage />);

    expect(await screen.findByText("Evidence record 1")).toBeInTheDocument();
    expect(screen.getAllByRole("article")).toHaveLength(24);
    expect(
      screen.getByText("Showing 24 of 30 matching records (30 loaded, 135 total).")
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Show 6 more" }));
    expect(screen.getAllByRole("article")).toHaveLength(30);

    await user.type(screen.getByRole("searchbox"), "Unique deep-search phrase");
    expect(screen.getAllByRole("article")).toHaveLength(1);
    expect(screen.getByText("Evidence record 30")).toBeInTheDocument();
    expect(
      screen.getByText("Showing 1 of 1 matching record (30 loaded, 135 total).")
    ).toBeInTheDocument();
  });
});
