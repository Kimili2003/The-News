import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import IntelligencePage from "./page";
import { createTopicRun, createTopicRunOnly, getIntelligenceGraph, getTopicRunGraph, getTopicRunReport, getTopicRunStatus, startTopicRun } from "@/lib/api/intelligence";
import type { IntelligenceGraphResponse, TopicRunGraphResponse, TopicRunReportResponse, TopicRunResponse, TopicRunStatusResponse } from "@/types/intelligence";

vi.mock("@/lib/api/intelligence", () => ({
  createTopicRun: vi.fn(),
  createTopicRunOnly: vi.fn(),
  startTopicRun: vi.fn(),
  getTopicRunStatus: vi.fn(),
  getIntelligenceGraph: vi.fn(),
  getTopicRunGraph: vi.fn(),
  getTopicRunReport: vi.fn()
}));

const graphResponse: IntelligenceGraphResponse = {
  goal: "Model Z",
  summary: {
    matchedEvents: 1,
    matchedClaims: 1,
    matchedRawItems: 1,
    matchedSources: 1,
    relationshipCount: 5,
    limitations: ["This is an evidence relationship graph over stored records, not autonomous GraphRAG simulation."]
  },
  nodes: [
    { id: "goal", nodeType: "goal", label: "Model Z", refId: null, description: "User goal.", status: null, score: null, sourceType: null, url: null, metadata: {} },
    { id: "event:event-1", nodeType: "event", label: "Official AI Lab releases Model Z", refId: "event-1", description: "Launch event.", status: "confirmed", score: 88, sourceType: null, url: null, metadata: { confidenceScore: 88, signalScore: 35 } },
    { id: "source:source-1", nodeType: "source", label: "Official AI Lab", refId: "source-1", description: null, status: null, score: 91, sourceType: "official", url: "https://example.test/model-z", metadata: { canConfirmFacts: true, canGenerateSignals: false } }
  ],
  edges: [
    { id: "goal->goal_matches_event->event:event-1", source: "goal", target: "event:event-1", edgeType: "goal_matches_event", label: "matches event", strength: 0.95, explanation: "The goal matched this event." },
    { id: "event:event-1->event_has_source->source:source-1", source: "event:event-1", target: "source:source-1", edgeType: "evidence_from_source", label: "from source", strength: 0.78, explanation: "Evidence is attributed to this source." }
  ],
  suggestedQuestions: ["What evidence supports or limits this claim: Official AI Lab released Model Z."]
};

const topicRunResponse: TopicRunResponse = {
  topicRun: {
    id: "topic-run-1",
    userId: null,
    topic: "具身智能",
    normalizedTopic: "具身智能",
    language: "zh",
    status: "completed",
    startedAt: "2026-06-05T00:00:00Z",
    finishedAt: "2026-06-05T00:00:01Z",
    rawItemsCount: 1,
    claimsCount: 1,
    evidenceCount: 1,
    eventsCount: 1,
    graphNodesCount: 5,
    graphEdgesCount: 4,
    finalReportId: "report-1",
    errorMessage: null,
    createdAt: "2026-06-05T00:00:00Z",
    queryPlan: {
      id: "query-plan-1",
      topicRunId: "topic-run-1",
      originalQuery: "具身智能",
      normalizedQuery: "具身智能",
      expandedQueries: ["具身智能", "embodied intelligence", "embodied AI", "robot learning"],
      languageVariants: ["具身智能", "embodied intelligence"],
      entityHints: ["robotics"],
      topicCategory: "robotics_ai",
      createdAt: "2026-06-05T00:00:00Z"
    },
    sourcePlan: {
      id: "source-plan-1",
      topicRunId: "topic-run-1",
      allowedSourceIds: ["source-1"],
      blockedSourceIds: ["source-2"],
      sourceTypes: ["company", "news"],
      policyReasons: {
        "source-1": { sourceName: "Official AI Lab", decision: "allowed", reason: "allowed" },
        "source-2": { sourceName: "Blocked Scraper", decision: "blocked", reason: "ingestion_method_not_fetchable" }
      },
      createdAt: "2026-06-05T00:00:00Z"
    }
  }
};

const topicReportResponse: TopicRunReportResponse = {
  topicRunId: "topic-run-1",
  report: {
    id: "report-1",
    topicRunId: "topic-run-1",
    title: "Evidence-backed intelligence brief: 具身智能",
    executiveSummary: "具身智能 has 1 reported claim and 1 visible evidence gap.",
    confirmedFindings: [],
    reportedClaims: [],
    communitySignals: [],
    disputedPoints: [],
    evidenceGaps: [{ id: "gap-1" }],
    keyEntities: [],
    timelineSummary: [],
    graphSummary: { nodes: 5, edges: 4 },
    sourceSummary: [],
    confidenceSummary: {},
    signalSummary: {},
    limitations: [],
    citations: [{ evidenceId: "evidence-1" }],
    createdAt: "2026-06-05T00:00:01Z"
  }
};

const topicGraphResponse: TopicRunGraphResponse = {
  topicRunId: "topic-run-1",
  graph: {
    id: "graph-view-1",
    topicRunId: "topic-run-1",
    graphBuildRunId: "graph-build-1",
    nodes: [{ id: "topic", type: "topic", label: "具身智能" }],
    edges: [{ id: "edge-1", type: "claim_supported_by_evidence", source: "claim-1", target: "evidence-1" }],
    layout: {},
    createdAt: "2026-06-05T00:00:01Z"
  }
};

const topicRunStatusResponse: TopicRunStatusResponse = {
  topicRunId: "topic-run-1",
  status: "completed",
  stages: [
    { stage: "ingestion", status: "succeeded" },
    { stage: "extraction", status: "succeeded" }
  ],
  counts: { rawItems: 1, events: 1, claims: 1, evidence: 1, graphNodes: 4, graphEdges: 3 },
  errors: [],
  warnings: []
};

describe("IntelligencePage", () => {
  beforeEach(() => {
    vi.mocked(getIntelligenceGraph).mockResolvedValue(graphResponse);
    vi.mocked(createTopicRun).mockResolvedValue(topicRunResponse);
    // The page now uses the split create+start flow with polling.
    vi.mocked(createTopicRunOnly).mockResolvedValue(topicRunResponse);
    vi.mocked(startTopicRun).mockResolvedValue(topicRunResponse);
    vi.mocked(getTopicRunStatus).mockResolvedValue(topicRunStatusResponse);
    vi.mocked(getTopicRunReport).mockResolvedValue(topicReportResponse);
    vi.mocked(getTopicRunGraph).mockResolvedValue(topicGraphResponse);
  });

  it("loads a goal graph and shows node details", async () => {
    render(<IntelligencePage />);

    expect(await screen.findByTestId("intelligence-summary")).toHaveTextContent("Relations");
    expect(screen.getByTestId("intelligence-graph")).toBeInTheDocument();
    expect(screen.getByTestId("intelligence-inspector")).toHaveTextContent("Official AI Lab releases Model Z");
  });

  it("automatically maps a new goal after input", async () => {
    render(<IntelligencePage />);
    await screen.findByTestId("intelligence-summary");

    await userEvent.clear(screen.getByTestId("intelligence-goal-input"));
    await userEvent.type(screen.getByTestId("intelligence-goal-input"), "OpenAI release");

    await waitFor(() => expect(getIntelligenceGraph).toHaveBeenLastCalledWith("OpenAI release"));
  });

  it("runs a topic intelligence workflow and shows report and policy data", async () => {
    render(<IntelligencePage />);
    await screen.findByTestId("intelligence-summary");

    await userEvent.clear(screen.getByTestId("intelligence-goal-input"));
    await userEvent.type(screen.getByTestId("intelligence-goal-input"), "具身智能");
    await userEvent.click(screen.getByTestId("topic-run-submit"));

    expect(await screen.findByTestId("topic-run-panel")).toHaveTextContent("embodied intelligence");
    expect(screen.getByTestId("topic-run-panel")).toHaveTextContent("Official AI Lab: allowed");
    expect(screen.getByTestId("topic-run-panel")).toHaveTextContent("1 evidence citation");
    expect(screen.getByTestId("topic-run-panel")).toHaveTextContent("visible evidence gap");
  });
});
