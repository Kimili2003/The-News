import { fetchJson, sendJson } from "./client";
import type { PersonalizedBrief, Watchlist, WatchlistItem, WatchlistMatch, WatchlistMatchMode, WatchlistTargetType } from "@/types/personalization";

export type WatchlistsResponse = {
  items: Watchlist[];
  total: number;
};

export type WatchlistResponse = {
  watchlist: Watchlist;
};

export type WatchlistItemsResponse = {
  items: WatchlistItem[];
};

export type WatchlistMatchesResponse = {
  items: WatchlistMatch[];
  total: number;
};

export function getWatchlists(): Promise<WatchlistsResponse> {
  return fetchJson<WatchlistsResponse>("/api/watchlists");
}

export function createWatchlist(payload: { name: string; description?: string }): Promise<WatchlistResponse> {
  return sendJson<WatchlistResponse>("/api/watchlists", "POST", payload);
}

export function getWatchlistItems(id: string): Promise<WatchlistItemsResponse> {
  return fetchJson<WatchlistItemsResponse>(`/api/watchlists/${id}/items`);
}

export function addWatchlistItem(
  id: string,
  payload: { targetType: WatchlistTargetType; targetValue: string; matchMode?: WatchlistMatchMode }
): Promise<{ item: WatchlistItem }> {
  return sendJson<{ item: WatchlistItem }>(`/api/watchlists/${id}/items`, "POST", payload);
}

export function deleteWatchlistItem(id: string, itemId: string): Promise<{ item: WatchlistItem }> {
  return sendJson<{ item: WatchlistItem }>(`/api/watchlists/${id}/items/${itemId}`, "DELETE");
}

export function recomputeWatchlistMatches(id: string): Promise<WatchlistMatchesResponse> {
  return sendJson<WatchlistMatchesResponse>(`/api/watchlists/${id}/recompute-matches`, "POST");
}

export function getPersonalizedBrief(watchlistId?: string): Promise<PersonalizedBrief> {
  return fetchJson<PersonalizedBrief>("/api/personalized/brief", { watchlistId });
}
