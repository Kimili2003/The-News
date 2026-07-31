import { render, screen, within } from "@testing-library/react";
import TopicRunsPage from "./page";
import { listTopicRuns } from "@/lib/api/intelligence";
import type { TopicRunItem } from "@/types/intelligence";

vi.mock("@/lib/api/intelligence", () => ({
  listTopicRuns: vi.fn()
}));

function run(overrides: Partial<TopicRunItem>): TopicRunItem {
  return {
    id: "run",
    topic: "Topic",
    normalizedTopic: "topic",
    language: "en",
    status: "completed",
    createdAt: "2026-07-30T00:00:00Z",
    startedAt: "2026-07-30T00:00:00Z",
    finishedAt: "2026-07-30T00:00:12Z",
    rawItemsCount: 1,
    claimsCount: 1,
    evidenceCount: 1,
    eventsCount: 1,
    graphNodesCount: 1,
    graphEdgesCount: 1,
    ...overrides
  };
}

describe("TopicRunsPage", () => {
  afterEach(() => vi.clearAllMocks());

  it("labels restart-interrupted runs without presenting a misleading duration", async () => {
    vi.mocked(listTopicRuns).mockResolvedValue({
      items: [
        run({
          id: "interrupted",
          topic: "Interrupted research",
          status: "failed",
          startedAt: "2026-01-01T00:00:00Z",
          finishedAt: "2026-07-30T00:00:00Z",
          errorMessage:
            "Pipeline was interrupted by a backend restart before this run completed."
        }),
        run({ id: "completed", topic: "Completed research" })
      ],
      total: 2,
      limit: 100,
      offset: 0
    });

    render(<TopicRunsPage />);

    const interruptedCard = (await screen.findByText("Interrupted research")).closest("article");
    const completedCard = screen.getByText("Completed research").closest("article");
    expect(interruptedCard).not.toBeNull();
    expect(completedCard).not.toBeNull();

    expect(within(interruptedCard!).getByText("Interrupted")).toBeInTheDocument();
    expect(within(interruptedCard!).queryByText(/\d+m \d+s/)).not.toBeInTheDocument();
    expect(within(completedCard!).getByText("12s")).toBeInTheDocument();
  });
});
