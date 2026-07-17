import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import WatchlistsPage from "./page";
import { addWatchlistItem, createWatchlist, deleteWatchlistItem, getWatchlistItems, getWatchlists, recomputeWatchlistMatches } from "@/lib/api/personalization";

vi.mock("@/lib/api/personalization", () => ({
  getWatchlists: vi.fn(),
  createWatchlist: vi.fn(),
  getWatchlistItems: vi.fn(),
  addWatchlistItem: vi.fn(),
  deleteWatchlistItem: vi.fn(),
  recomputeWatchlistMatches: vi.fn()
}));

const watchlist = {
  id: "wl-1",
  userId: "user-1",
  name: "NVIDIA",
  description: null,
  createdAt: "2026-06-05T00:00:00Z",
  updatedAt: "2026-06-05T00:00:00Z",
  itemCount: 1
};

const item = {
  id: "item-1",
  watchlistId: "wl-1",
  targetType: "company" as const,
  targetValue: "NVIDIA",
  matchMode: "exact" as const,
  targetEntityId: null,
  targetSourceId: null,
  createdAt: "2026-06-05T00:00:00Z",
  updatedAt: "2026-06-05T00:00:00Z"
};

describe("WatchlistsPage", () => {
  beforeEach(() => {
    vi.mocked(getWatchlists).mockResolvedValue({ items: [watchlist], total: 1 });
    vi.mocked(getWatchlistItems).mockResolvedValue({ items: [item] });
    vi.mocked(createWatchlist).mockResolvedValue({ watchlist: { ...watchlist, id: "wl-2", name: "EU AI Act", itemCount: 0 } });
    vi.mocked(addWatchlistItem).mockResolvedValue({ item: { ...item, id: "item-2", targetValue: "robotics" } });
    vi.mocked(deleteWatchlistItem).mockResolvedValue({ item });
    vi.mocked(recomputeWatchlistMatches).mockResolvedValue({ items: [], total: 3 });
  });

  it("renders watchlist management and match recompute feedback", async () => {
    render(<WatchlistsPage />);

    expect(await screen.findByText("Personalization changes ranking, not evidence status.")).toBeInTheDocument();
    expect((await screen.findAllByText("NVIDIA")).length).toBeGreaterThan(0);
    expect(await screen.findByText("exact")).toBeInTheDocument();

    await userEvent.type(screen.getByPlaceholderText("NVIDIA, EU AI Act, robotics"), "EU AI Act");
    await userEvent.click(screen.getByRole("button", { name: "Create" }));
    await waitFor(() => expect(createWatchlist).toHaveBeenCalledWith({ name: "EU AI Act" }));

    await userEvent.type(screen.getByPlaceholderText("NVIDIA"), "robotics");
    await userEvent.click(screen.getByRole("button", { name: "Add" }));
    await waitFor(() => expect(addWatchlistItem).toHaveBeenCalled());

    await userEvent.click(screen.getByRole("button", { name: "Recompute matches" }));
    expect(await screen.findByText("3 match records with reasons and scores.")).toBeInTheDocument();
    await waitFor(() => expect(getWatchlistItems).toHaveBeenLastCalledWith("wl-2"));
  });
});
