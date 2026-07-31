import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import WorkspacePage from "./page";
import {
  askTopicGraphRag,
  cancelTopicRun,
  createTopicRunOnly,
  getTopicRunGraph,
  getTopicRunReport,
  listDiscoveryCategories,
  saveTopicRun,
  startTopicRunStream
} from "@/lib/api/intelligence";
import type { TopicRunResponse } from "@/types/intelligence";

vi.mock("@/lib/api/intelligence", () => ({
  askTopicGraphRag: vi.fn(),
  cancelTopicRun: vi.fn(),
  createTopicRunOnly: vi.fn(),
  getTopicRunGraph: vi.fn(),
  getTopicRunReport: vi.fn(),
  listDiscoveryCategories: vi.fn(),
  saveTopicRun: vi.fn(),
  startTopicRunStream: vi.fn()
}));

type EventCallback = EventListenerOrEventListenerObject;

class MockEventSource {
  static instances: MockEventSource[] = [];

  readonly url: string;
  closed = false;
  onopen: ((event: Event) => void) | null = null;
  onerror: ((event: Event) => void) | null = null;
  private listeners = new Map<string, EventCallback[]>();

  constructor(url: string | URL) {
    this.url = String(url);
    MockEventSource.instances.push(this);
  }

  addEventListener(type: string, callback: EventCallback) {
    const callbacks = this.listeners.get(type) ?? [];
    callbacks.push(callback);
    this.listeners.set(type, callbacks);
  }

  close() {
    this.closed = true;
  }

  open() {
    this.onopen?.(new Event("open"));
  }

  fail() {
    this.onerror?.(new Event("error"));
  }

  emit(type: string, payload: unknown) {
    const event = new MessageEvent(type, { data: JSON.stringify(payload) });
    for (const callback of this.listeners.get(type) ?? []) {
      if (typeof callback === "function") callback(event);
      else callback.handleEvent(event);
    }
  }
}

const CREATED_RUN: TopicRunResponse = {
  topicRun: {
    id: "run-1",
    topic: "Realtime topic",
    normalizedTopic: "realtime topic",
    language: "en",
    status: "pending",
    createdAt: "2026-07-30T00:00:00Z",
    rawItemsCount: 0,
    claimsCount: 0,
    evidenceCount: 0,
    eventsCount: 0,
    graphNodesCount: 0,
    graphEdgesCount: 0
  }
};

describe("WorkspacePage realtime workflow", () => {
  beforeEach(() => {
    MockEventSource.instances = [];
    vi.stubGlobal("EventSource", MockEventSource);
    vi.mocked(listDiscoveryCategories).mockResolvedValue({
      items: [
        {
          key: "news",
          label: "News",
          sourceType: "news",
          canConfirmFacts: false,
          ready: true,
          configurationHint: null
        }
      ],
      realIngestionEnabled: true
    });
    vi.mocked(createTopicRunOnly).mockResolvedValue(CREATED_RUN);
    vi.mocked(startTopicRunStream).mockResolvedValue({
      topicRunId: "run-1",
      phase: "crawl",
      started: true,
      status: "pending"
    });
    vi.mocked(cancelTopicRun).mockResolvedValue(CREATED_RUN);
    vi.mocked(saveTopicRun).mockResolvedValue(CREATED_RUN);
    vi.mocked(getTopicRunReport).mockRejectedValue(new Error("not used"));
    vi.mocked(getTopicRunGraph).mockRejectedValue(new Error("not used"));
    vi.mocked(askTopicGraphRag).mockRejectedValue(new Error("not used"));
  });

  afterEach(() => {
    vi.clearAllMocks();
    vi.unstubAllGlobals();
  });

  it("explains the evidence engine before a run starts", async () => {
    render(<WorkspacePage />);

    expect(
      await screen.findByRole("heading", { name: /search the web/i })
    ).toBeInTheDocument();
    expect(screen.getByText("Federated discovery")).toBeInTheDocument();
    expect(screen.getByText("Evidence policy")).toBeInTheDocument();
    expect(screen.getByText("Grounded synthesis")).toBeInTheDocument();
    expect(screen.getByText("RAG + GraphRAG")).toBeInTheDocument();
    expect(screen.getByText(/1 selected · 1 ready/i)).toBeInTheDocument();
  });

  it("starts the phase with POST before opening SSE and keeps native reconnect active", async () => {
    const user = userEvent.setup();
    render(<WorkspacePage />);
    await screen.findByText("News");

    await user.type(screen.getByTestId("workspace-topic"), "Realtime topic");
    await user.click(screen.getByTestId("workspace-start"));

    await waitFor(() => expect(startTopicRunStream).toHaveBeenCalledWith("run-1", "crawl"));
    expect(MockEventSource.instances).toHaveLength(1);
    const stream = MockEventSource.instances[0];
    expect(stream.url).toContain("/api/topic-runs/run-1/stream");
    expect(stream.url).toContain("phase=crawl");
    expect(stream.url).not.toContain("restarted=1");

    act(() => stream.open());
    expect(screen.getByTestId("pipeline-connection")).toHaveTextContent("Live");

    act(() => stream.fail());
    expect(stream.closed).toBe(false);
    expect(screen.getByTestId("pipeline-connection")).toHaveTextContent("Reconnecting");
    expect(screen.queryByText(/connection ended unexpectedly/i)).not.toBeInTheDocument();
  });

  it("defaults to a balanced mix that includes a primary paper source", async () => {
    vi.mocked(listDiscoveryCategories).mockResolvedValue({
      items: [
        {
          key: "news",
          label: "News",
          sourceType: "news",
          canConfirmFacts: false,
          ready: true,
          configurationHint: null
        },
        {
          key: "encyclopedia",
          label: "Encyclopedia",
          sourceType: "academic",
          canConfirmFacts: false,
          ready: true,
          configurationHint: null
        },
        {
          key: "academic",
          label: "Academic (arXiv)",
          sourceType: "academic",
          canConfirmFacts: true,
          ready: true,
          configurationHint: null
        },
        {
          key: "hackernews",
          label: "Hacker News",
          sourceType: "forum",
          canConfirmFacts: false,
          ready: true,
          configurationHint: null
        },
        {
          key: "semantic_scholar",
          label: "Academic index",
          sourceType: "academic",
          canConfirmFacts: false,
          ready: true,
          configurationHint: null
        }
      ],
      realIngestionEnabled: true
    });
    const user = userEvent.setup();
    render(<WorkspacePage />);
    await screen.findByText("Academic index");

    await user.type(screen.getByTestId("workspace-topic"), "Responsive defaults");
    await user.click(screen.getByTestId("workspace-start"));

    await waitFor(() =>
      expect(createTopicRunOnly).toHaveBeenCalledWith("Responsive defaults", [
        "news",
        "encyclopedia",
        "academic",
        "hackernews",
        "semantic_scholar"
      ])
    );
  });

  it("does not let a delayed create response restore a reset workflow", async () => {
    let resolveCreate: ((value: TopicRunResponse) => void) | undefined;
    vi.mocked(createTopicRunOnly).mockReturnValue(
      new Promise((resolve) => {
        resolveCreate = resolve;
      })
    );
    const user = userEvent.setup();
    render(<WorkspacePage />);
    await screen.findByText("News");

    await user.type(screen.getByTestId("workspace-topic"), "Reset race");
    await user.click(screen.getByTestId("workspace-start"));
    await user.click(screen.getByTestId("workspace-reset"));

    await act(async () => {
      resolveCreate?.(CREATED_RUN);
      await Promise.resolve();
    });

    await waitFor(() => expect(cancelTopicRun).toHaveBeenCalledWith("run-1"));
    expect(startTopicRunStream).not.toHaveBeenCalled();
    expect(MockEventSource.instances).toHaveLength(0);
    expect(screen.getByTestId("workspace-start")).toBeInTheDocument();
  });

  it("shows the concrete backend reason when collection returns no sources", async () => {
    const user = userEvent.setup();
    render(<WorkspacePage />);
    await screen.findByText("News");

    await user.type(screen.getByTestId("workspace-topic"), "No-source topic");
    await user.click(screen.getByTestId("workspace-start"));
    await waitFor(() => expect(MockEventSource.instances).toHaveLength(1));

    act(() => {
      MockEventSource.instances[0].emit("terminal", {
        status: "partial_success",
        counts: {
          rawItems: 0,
          claims: 0,
          evidence: 0,
          events: 0,
          graphNodes: 0,
          graphEdges: 0
        },
        warnings: ["REAL_INGESTION_ENABLED is false"],
        discovery: {
          write_blocked: true,
          skipped: [
            {
              source: "news",
              reason: "REAL_INGESTION_ENABLED is false"
            }
          ]
        }
      });
    });

    expect(await screen.findByText("External collection is disabled")).toBeInTheDocument();
    expect(
      screen.getByText("External collection is disabled by the backend configuration.")
    ).toBeInTheDocument();
    expect(screen.getByText("The source collection is ready to review.")).toBeInTheDocument();
  });

  it("validates the combined topic and focus length before creating a run", async () => {
    const user = userEvent.setup();
    render(<WorkspacePage />);
    await screen.findByText("News");

    fireEvent.change(screen.getByTestId("workspace-topic"), {
      target: { value: "T".repeat(180) }
    });
    fireEvent.change(screen.getByTestId("workspace-argument"), {
      target: { value: "F".repeat(100) }
    });
    await user.click(screen.getByTestId("workspace-start"));

    expect(
      screen.getByText(/topic and focus together must be 240 characters or fewer/i)
    ).toBeInTheDocument();
    expect(createTopicRunOnly).not.toHaveBeenCalled();
  });

  it("blocks research when source availability fails and recovers after retry", async () => {
    vi.mocked(listDiscoveryCategories).mockRejectedValueOnce(new Error("offline"));
    const user = userEvent.setup();
    render(<WorkspacePage />);

    expect(
      await screen.findByText(/source availability could not be loaded/i)
    ).toBeInTheDocument();
    await user.type(screen.getByTestId("workspace-topic"), "Resilient research");
    expect(screen.getByTestId("workspace-start")).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("News")).toBeInTheDocument();
    expect(screen.getByTestId("workspace-start")).toBeEnabled();
  });

  it("shows an externally cancelled run as cancelled instead of failed or complete", async () => {
    const user = userEvent.setup();
    render(<WorkspacePage />);
    await screen.findByText("News");

    await user.type(screen.getByTestId("workspace-topic"), "Cancelled topic");
    await user.click(screen.getByTestId("workspace-start"));
    await waitFor(() => expect(MockEventSource.instances).toHaveLength(1));

    act(() => {
      MockEventSource.instances[0].emit("terminal", {
        status: "cancelled",
        counts: {
          rawItems: 1,
          claims: 0,
          evidence: 0,
          events: 0,
          graphNodes: 0,
          graphEdges: 0
        }
      });
    });

    expect(
      await screen.findByRole("heading", { name: "This run was cancelled" })
    ).toBeInTheDocument();
    expect(screen.queryByText("Analysis complete")).not.toBeInTheDocument();
    expect(screen.queryByText("The collection is ready.")).not.toBeInTheDocument();
  });

  it("shows claim-level citations, source coverage, and graph scale in the result", async () => {
    vi.mocked(getTopicRunReport).mockResolvedValue({
      topicRunId: "run-1",
      report: {
        id: "report-1",
        topicRunId: "run-1",
        title: "Evidence-backed brief",
        executiveSummary: "One reported claim with visible lineage.",
        confirmedFindings: [],
        reportedClaims: [
          {
            claimId: "claim-1",
            text: "C2PA defines an open provenance standard.",
            status: "supported",
            confidenceScore: 0.82,
            citations: [
              {
                evidenceId: "evidence-1",
                sourceName: "[DISCOVERY] Wikipedia",
                url: "https://en.wikipedia.org/wiki/C2PA",
                evidenceText: "C2PA is an open technical standard.",
                supportType: "mentions"
              }
            ]
          }
        ],
        communitySignals: [
          {
            claimId: "claim-2",
            text: "Hi HN,<p>A provenance signal.</p>",
            status: "unverified",
            confidenceScore: 1,
            citations: []
          }
        ],
        disputedPoints: [],
        evidenceGaps: [],
        keyEntities: [],
        timelineSummary: [],
        graphSummary: { nodes: 12, edges: 18 },
        sourceSummary: [
          {
            id: "source-1",
            name: "[DISCOVERY] Wikipedia",
            sourceType: "academic"
          }
        ],
        confidenceSummary: {},
        signalSummary: {},
        limitations: [],
        citations: [{ evidenceId: "evidence-1" }],
        createdAt: "2026-07-30T00:00:00Z"
      }
    });
    vi.mocked(getTopicRunGraph).mockResolvedValue({
      topicRunId: "run-1",
      graph: {
        id: "graph-1",
        topicRunId: "run-1",
        nodes: [],
        edges: [],
        createdAt: "2026-07-30T00:00:00Z"
      }
    });
    const user = userEvent.setup();
    render(<WorkspacePage />);
    await screen.findByText("News");

    await user.type(screen.getByTestId("workspace-topic"), "Evidence lineage");
    await user.click(screen.getByTestId("workspace-start"));
    await waitFor(() => expect(MockEventSource.instances).toHaveLength(1));
    act(() => {
      MockEventSource.instances[0].emit("raw_item", {
        id: "raw-1",
        title: "C2PA",
        url: "https://example.com/c2pa",
        snippet: "C2PA is an open technical standard.",
        sourceType: "academic",
        sourceName: "Wikipedia",
        discoveryCategory: "encyclopedia",
        publisher: "Wikipedia",
        evidenceRole: {
          code: "encyclopedic",
          label: "Background context",
          tone: "blue",
          canConfirmFacts: false,
          requiresCorroboration: true,
          hint: "Context"
        }
      });
      MockEventSource.instances[0].emit("terminal", {
        status: "partial_success",
        counts: {
          rawItems: 1,
          claims: 0,
          evidence: 0,
          events: 0,
          graphNodes: 0,
          graphEdges: 0
        }
      });
    });

    await user.click(await screen.findByTestId("workspace-analyze"));
    await waitFor(() => expect(MockEventSource.instances).toHaveLength(2));
    act(() => {
      MockEventSource.instances[1].emit("terminal", {
        status: "completed",
        counts: {
          rawItems: 1,
          claims: 1,
          evidence: 1,
          events: 1,
          graphNodes: 12,
          graphEdges: 18
        }
      });
    });

    expect(await screen.findByText("C2PA defines an open provenance standard.")).toBeInTheDocument();
    expect(screen.getByText("Inspect supporting evidence")).toBeInTheDocument();
    expect(screen.getByText("12")).toBeInTheDocument();
    expect(screen.getByText("18")).toBeInTheDocument();
    expect(screen.getByText("Source coverage")).toBeInTheDocument();
    expect(screen.getByText("Hi HN, A provenance signal.")).toBeInTheDocument();
    expect(screen.queryByText("100% confidence")).not.toBeInTheDocument();
  });
});
