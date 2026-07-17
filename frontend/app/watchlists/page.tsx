"use client";

import { FormEvent, useEffect, useState } from "react";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { WatchlistCard } from "@/components/personalization/WatchlistCard";
import { WatchlistItemBadge } from "@/components/personalization/WatchlistItemBadge";
import { addWatchlistItem, createWatchlist, deleteWatchlistItem, getWatchlistItems, getWatchlists, recomputeWatchlistMatches } from "@/lib/api/personalization";
import type { Watchlist, WatchlistItem, WatchlistTargetType } from "@/types/personalization";

const TARGET_TYPES: WatchlistTargetType[] = ["company", "technology", "policy", "topic", "source", "region", "person", "product", "model", "repo", "organization", "lab", "paper", "entity"];

export default function WatchlistsPage() {
  const [watchlists, setWatchlists] = useState<Watchlist[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [items, setItems] = useState<WatchlistItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [targetType, setTargetType] = useState<WatchlistTargetType>("company");
  const [targetValue, setTargetValue] = useState("");
  const [matchCount, setMatchCount] = useState<number | null>(null);

  function load() {
    setLoading(true);
    setError(null);
    getWatchlists()
      .then((response) => {
        setWatchlists(response.items);
        setSelectedId((current) => current ?? response.items[0]?.id ?? null);
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }

  useEffect(load, []);

  useEffect(() => {
    if (!selectedId) {
      setItems([]);
      return;
    }
    getWatchlistItems(selectedId)
      .then((response) => setItems(response.items))
      .catch((err: Error) => setError(err.message));
  }, [selectedId]);

  function submitWatchlist(event: FormEvent) {
    event.preventDefault();
    if (!name.trim()) return;
    createWatchlist({ name: name.trim() })
      .then((response) => {
        setWatchlists((current) => [response.watchlist, ...current]);
        setSelectedId(response.watchlist.id);
        setName("");
      })
      .catch((err: Error) => setError(err.message));
  }

  function submitItem(event: FormEvent) {
    event.preventDefault();
    if (!selectedId || !targetValue.trim()) return;
    addWatchlistItem(selectedId, { targetType, targetValue: targetValue.trim() })
      .then((response) => {
        setItems((current) => [...current, response.item]);
        setWatchlists((current) =>
          current.map((watchlist) => (watchlist.id === selectedId ? { ...watchlist, itemCount: watchlist.itemCount + 1 } : watchlist))
        );
        setTargetValue("");
        setMatchCount(null);
      })
      .catch((err: Error) => setError(err.message));
  }

  function removeItem(itemId: string) {
    if (!selectedId) return;
    deleteWatchlistItem(selectedId, itemId)
      .then(() => {
        setItems((current) => current.filter((item) => item.id !== itemId));
        setWatchlists((current) =>
          current.map((watchlist) => (watchlist.id === selectedId ? { ...watchlist, itemCount: Math.max(0, watchlist.itemCount - 1) } : watchlist))
        );
      })
      .catch((err: Error) => setError(err.message));
  }

  function recompute() {
    if (!selectedId) return;
    Promise.all([recomputeWatchlistMatches(selectedId), getWatchlistItems(selectedId)])
      .then(([matchResponse, itemResponse]) => {
        setMatchCount(matchResponse.total);
        setItems(itemResponse.items);
      })
      .catch((err: Error) => setError(err.message));
  }

  const selected = watchlists.find((watchlist) => watchlist.id === selectedId) ?? null;

  return (
    <div className="page-stack">
      <section className="page-header">
        <div>
          <h1>Watchlists</h1>
          <p>Declared interests for evidence-backed personalization.</p>
        </div>
      </section>

      <p className="safety-note">Personalization changes ranking, not evidence status.</p>

      <form className="filter-bar compact-form" onSubmit={submitWatchlist} aria-label="Create watchlist">
        <label>
          Watchlist name
          <input data-testid="watchlist-name-input" value={name} onChange={(event) => setName(event.target.value)} placeholder="NVIDIA, EU AI Act, robotics" />
        </label>
        <button data-testid="watchlist-create-button" type="submit">Create</button>
      </form>

      {loading ? <LoadingState message="Loading watchlists..." /> : null}
      {error ? <ErrorState message={error} onRetry={load} /> : null}

      {!loading && !error && watchlists.length === 0 ? <EmptyState message="No watchlists yet." /> : null}

      <div className="watchlist-layout">
        <section className="watchlist-list" aria-label="Watchlists">
          {watchlists.map((watchlist) => (
            <WatchlistCard key={watchlist.id} watchlist={watchlist} selected={watchlist.id === selectedId} onSelect={setSelectedId} />
          ))}
        </section>

        {selected ? (
          <section className="section-band">
            <h2>{selected.name}</h2>
            <form className="filter-bar compact-form" onSubmit={submitItem} aria-label="Add watchlist item">
              <label>
                Type
                <select data-testid="watchlist-item-type-select" value={targetType} onChange={(event) => setTargetType(event.target.value as WatchlistTargetType)}>
                  {TARGET_TYPES.map((type) => (
                    <option key={type} value={type}>
                      {type}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Target
                <input data-testid="watchlist-item-target-input" value={targetValue} onChange={(event) => setTargetValue(event.target.value)} placeholder="NVIDIA" />
              </label>
              <button data-testid="watchlist-item-add-button" type="submit">Add</button>
            </form>
            <div className="badge-row">
              {items.map((item) => (
                <WatchlistItemBadge key={item.id} item={item} onDelete={removeItem} />
              ))}
            </div>
            <button data-testid="watchlist-recompute-button" type="button" onClick={recompute}>
              Recompute matches
            </button>
            {matchCount !== null ? <p className="muted">{matchCount} match records with reasons and scores.</p> : null}
          </section>
        ) : null}
      </div>
    </div>
  );
}
