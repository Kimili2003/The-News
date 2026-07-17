import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import RawItemsPage from "./page";
import { fetchSources, getRawItems } from "@/lib/api/raw-items";
import type { RawItem } from "@/types/raw-item";

vi.mock("@/lib/api/raw-items", () => ({
  fetchSources: vi.fn(),
  getRawItems: vi.fn()
}));

const rawItem: RawItem = {
  id: "raw-1",
  sourceId: "source-1",
  sourceType: "news",
  url: "https://example.com/story",
  canonicalUrl: "https://example.com/story",
  title: "Real fetched story",
  snippet: "A real source item fetched by the ingestion job.",
  rawText: null,
  author: null,
  publishedAt: "2026-01-01T00:00:00Z",
  fetchedAt: "2026-01-01T01:00:00Z",
  language: "en",
  rawHash: "hash",
  contentHash: null,
  reviewStatus: "pending",
  dataOrigin: "real_ingestion",
  reviewedAt: null,
  reviewNotes: null,
  ignoredAt: null,
  duplicateOfRawItemId: null,
  pipelineRunId: "run-1",
  ingestionMetadata: null,
  adminMetadata: {
    dataOrigin: "real_ingestion",
    isSeedOrFixture: false,
    sourceCanConfirmFacts: false,
    sourceCanGenerateSignals: true,
    classificationBoundary: "Raw fetched source record.",
    duplicateCandidateCount: 0
  },
  createdAt: "2026-01-01T01:00:00Z",
  source: {
    id: "source-1",
    name: "Example News",
    sourceType: "news",
    reliabilityScore: 70,
    url: "https://example.com",
    domainExpertise: ["ai"]
  }
};

describe("RawItemsPage", () => {
  beforeEach(() => {
    vi.mocked(fetchSources).mockReset();
    vi.mocked(getRawItems).mockReset();
  });

  it("loads real ingestion raw items", async () => {
    vi.mocked(getRawItems).mockResolvedValue({ items: [rawItem], limit: 20, offset: 0, total: 1 });
    render(<RawItemsPage />);

    expect(screen.getByText("Loading raw items...")).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Real fetched story" })).toHaveAttribute("href", "https://example.com/story");
    expect(screen.getAllByText("real ingestion").length).toBeGreaterThan(0);
    expect(screen.getByText("Example News")).toBeInTheDocument();
  });

  it("renders empty state", async () => {
    vi.mocked(getRawItems).mockResolvedValue({ items: [], limit: 20, offset: 0, total: 0 });
    render(<RawItemsPage />);

    expect(await screen.findByText("No raw items found.")).toBeInTheDocument();
  });

  it("renders error state and retries", async () => {
    vi.mocked(getRawItems).mockRejectedValueOnce(new Error("API unavailable")).mockResolvedValueOnce({ items: [rawItem], limit: 20, offset: 0, total: 1 });
    render(<RawItemsPage />);

    expect(await screen.findByText("API unavailable")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(screen.getByRole("link", { name: "Real fetched story" })).toBeInTheDocument());
  });

  it("runs fetch sources and refreshes raw items", async () => {
    vi.mocked(getRawItems).mockResolvedValue({ items: [rawItem], limit: 20, offset: 0, total: 1 });
    vi.mocked(fetchSources).mockResolvedValue({
      pipelineRun: {
        id: "run-1",
        jobType: "fetch_sources",
        status: "succeeded",
        startedAt: "2026-01-01T00:00:00Z",
        finishedAt: "2026-01-01T00:00:01Z",
        sourceCount: 4,
        fetchedCount: 8,
        insertedCount: 2,
        duplicateCount: 6,
        skippedCount: 0,
        failedCount: 0,
        errorMessage: null,
        parameters: { limitPerSource: 3 },
        createdAt: "2026-01-01T00:00:00Z",
        steps: []
      }
    });
    render(<RawItemsPage />);

    expect(await screen.findByRole("link", { name: "Real fetched story" })).toBeInTheDocument();
    fireEvent.change(screen.getByTestId("raw-items-fetch-limit"), { target: { value: "4" } });
    await userEvent.click(screen.getByTestId("raw-items-fetch-button"));

    await waitFor(() => expect(fetchSources).toHaveBeenCalledWith({ limitPerSource: 4, dryRun: false }));
    expect(await screen.findByTestId("raw-items-fetch-summary")).toHaveTextContent("succeeded");
    expect(screen.getByTestId("raw-items-fetch-summary")).toHaveTextContent("Inserted");
    expect(vi.mocked(getRawItems).mock.calls.length).toBeGreaterThan(1);
  });
});
