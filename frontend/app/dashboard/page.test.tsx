import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import DashboardPage from "./page";
import { getEvents } from "@/lib/api/events";
import type { EventSummary } from "@/types/event";

vi.mock("@/lib/api/events", () => ({
  getEvents: vi.fn()
}));

const event: EventSummary = {
  id: "evt-1",
  title: "Confirmed model release",
  summary: "Release with evidence-linked claims.",
  category: "ai",
  status: "confirmed",
  importanceScore: 80,
  confidenceScore: 90,
  signalScore: 40,
  firstSeenAt: "2026-01-01T00:00:00Z",
  lastUpdatedAt: "2026-01-02T00:00:00Z",
  claimCount: 2,
  evidenceCount: 2,
  sourceCount: 2,
  disputedClaimCount: 1
};

const reportedEvent: EventSummary = {
  ...event,
  id: "evt-2",
  title: "Reported raw item event",
  status: "reported",
  confidenceScore: 0,
  signalScore: 0,
  disputedClaimCount: 0
};

describe("DashboardPage", () => {
  beforeEach(() => {
    vi.mocked(getEvents).mockReset();
  });

  it("renders loading then event cards from the API response", async () => {
    vi.mocked(getEvents).mockResolvedValue({ items: [event], limit: 20, offset: 0, total: 1 });
    render(<DashboardPage />);

    expect(screen.getByText("Loading evidence brief...")).toBeInTheDocument();
    expect((await screen.findAllByText("Confirmed model release")).length).toBeGreaterThan(0);
    expect(screen.getAllByText("Confidence Score").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Signal Score").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Disputed").length).toBeGreaterThan(0);
  expect(screen.getAllByRole("link", { name: "Confirmed model release" })[0]).toHaveAttribute("href", "/events/evt-1");
  });

  it("renders empty state", async () => {
    vi.mocked(getEvents).mockResolvedValue({ items: [], limit: 20, offset: 0, total: 0 });
    render(<DashboardPage />);

    expect((await screen.findAllByText("No evidence-backed events found.")).length).toBeGreaterThan(0);
  });

  it("shows reported events in developing events", async () => {
    vi.mocked(getEvents).mockResolvedValue({ items: [reportedEvent], limit: 20, offset: 0, total: 1 });
    render(<DashboardPage />);

    expect(await screen.findByRole("heading", { name: "Developing Events" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Reported raw item event" })).toHaveAttribute("href", "/events/evt-2");
  });

  it("renders error state and retry affordance", async () => {
    vi.mocked(getEvents).mockRejectedValueOnce(new Error("API unavailable")).mockResolvedValueOnce({ items: [event], limit: 20, offset: 0, total: 1 });
    render(<DashboardPage />);

    expect(await screen.findByText("API unavailable")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(screen.getAllByText("Confirmed model release").length).toBeGreaterThan(0));
  });
});
