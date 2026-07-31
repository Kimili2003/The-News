import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import TopicRunDetailPage from "./page";
import {
  analyzeTopicRun,
  getTopicRun,
  getTopicRunGraph,
  getTopicRunReport,
  getTopicRunStatus,
  startTopicRun
} from "@/lib/api/intelligence";
import type { IntelligenceReportItem, TopicRunStatusResponse } from "@/types/intelligence";

vi.mock("next/navigation", () => ({
  useParams: () => ({ id: "run-1" }),
  useSearchParams: () => new URLSearchParams()
}));

vi.mock("@/lib/api/intelligence", () => ({
  analyzeTopicRun: vi.fn(),
  askTopicGraphRag: vi.fn(),
  getTopicRun: vi.fn(),
  getTopicRunGraph: vi.fn(),
  getTopicRunReport: vi.fn(),
  getTopicRunStatus: vi.fn(),
  startTopicRun: vi.fn()
}));

const STATUS: TopicRunStatusResponse = {
  topicRunId: "run-1",
  status: "partial_success",
  stages: [{ stage: "completed", status: "succeeded" }],
  counts: {
    rawItems: 3,
    claims: 2,
    evidence: 2,
    events: 1,
    graphNodes: 0,
    graphEdges: 0
  },
  errors: [],
  warnings: ["One provider returned no result."]
};

const REPORT: IntelligenceReportItem = {
  id: "report-1",
  topicRunId: "run-1",
  title: "A traceable brief",
  executiveSummary: "Evidence-backed summary.",
  confirmedFindings: [],
  reportedClaims: [],
  communitySignals: [],
  disputedPoints: [],
  evidenceGaps: [],
  keyEntities: [],
  timelineSummary: [],
  graphSummary: {},
  sourceSummary: [],
  confidenceSummary: {},
  signalSummary: {},
  limitations: [],
  citations: [],
  createdAt: "2026-07-30T00:00:00Z"
};

describe("TopicRunDetailPage", () => {
  beforeEach(() => {
    vi.mocked(getTopicRunStatus).mockResolvedValue(STATUS);
    vi.mocked(getTopicRun).mockResolvedValue({
      topicRun: {
        id: "run-1",
        topic: "A traceable brief",
        normalizedTopic: "a traceable brief",
        language: "en",
        status: "partial_success",
        createdAt: "2026-07-30T00:00:00Z",
        startedAt: "2026-07-30T00:00:00Z",
        finishedAt: "2026-07-30T00:00:11Z",
        rawItemsCount: 3,
        claimsCount: 2,
        evidenceCount: 2,
        eventsCount: 1,
        graphNodesCount: 0,
        graphEdgesCount: 0
      }
    });
    vi.mocked(getTopicRunReport).mockResolvedValue({
      topicRunId: "run-1",
      report: REPORT
    });
    vi.mocked(getTopicRunGraph).mockRejectedValue(new Error("No graph"));
    vi.mocked(startTopicRun).mockResolvedValue({ topicRun: {} } as never);
    vi.mocked(analyzeTopicRun).mockResolvedValue({ topicRun: {} } as never);
  });

  afterEach(() => vi.clearAllMocks());

  it("treats partial success as terminal and supports arrow-key tab navigation", async () => {
    const user = userEvent.setup();
    render(<TopicRunDetailPage />);

    expect(await screen.findByText("A traceable brief")).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "100");
    expect(await screen.findByLabelText("Elapsed time 11s")).toHaveTextContent("11s");

    const briefTab = screen.getByRole("tab", { name: "Brief" });
    const graphTab = screen.getByRole("tab", { name: "Evidence Graph" });
    expect(briefTab).toHaveAttribute("tabindex", "0");
    expect(graphTab).toHaveAttribute("tabindex", "-1");

    briefTab.focus();
    await user.keyboard("{ArrowRight}");

    expect(graphTab).toHaveAttribute("aria-selected", "true");
    expect(graphTab).toHaveFocus();
    expect(screen.getByRole("tabpanel")).toHaveAccessibleName("Evidence Graph");
  });

  it("shows cancelled as a neutral terminal state without loading artifacts", async () => {
    vi.mocked(getTopicRunStatus).mockResolvedValue({
      ...STATUS,
      status: "cancelled",
      progress: {
        phase: "crawl",
        stage: "discovery",
        percent: 36,
        message: "Collection cancelled.",
        elapsedSeconds: 2
      }
    });

    render(<TopicRunDetailPage />);

    expect(await screen.findByRole("heading", { name: "This run was cancelled" })).toBeInTheDocument();
    expect(screen.getByText("Cancelled", { selector: ".eyebrow" })).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "36");
    expect(getTopicRunReport).not.toHaveBeenCalled();
    expect(getTopicRunGraph).not.toHaveBeenCalled();
  });
});
