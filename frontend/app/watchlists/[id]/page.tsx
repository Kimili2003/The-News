"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { WatchlistItemBadge } from "@/components/personalization/WatchlistItemBadge";
import { WatchlistMatchReason } from "@/components/personalization/WatchlistMatchReason";
import { getWatchlistItems, recomputeWatchlistMatches } from "@/lib/api/personalization";
import type { WatchlistItem, WatchlistMatch } from "@/types/personalization";

export default function WatchlistDetailPage() {
  const params = useParams<{ id: string }>();
  const watchlistId = params.id;
  const [items, setItems] = useState<WatchlistItem[]>([]);
  const [matches, setMatches] = useState<WatchlistMatch[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  function load(id: string) {
    setLoading(true);
    setError(null);
    Promise.all([getWatchlistItems(id), recomputeWatchlistMatches(id)])
      .then(([itemResponse, matchResponse]) => {
        setItems(itemResponse.items);
        setMatches(matchResponse.items);
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    load(watchlistId);
  }, [watchlistId]);

  return (
    <div className="page-stack">
      <section className="page-header">
        <div>
          <h1>Watchlist Detail</h1>
          <p>Match reasons are recorded so personalization remains inspectable.</p>
        </div>
      </section>

      {loading ? <LoadingState message="Loading watchlist detail..." /> : null}
      {error && watchlistId ? <ErrorState message={error} onRetry={() => load(watchlistId)} /> : null}

      {!loading && !error ? (
        <>
          <section className="section-band">
            <h2>Items</h2>
            <div className="badge-row">
              {items.map((item) => (
                <WatchlistItemBadge key={item.id} item={item} />
              ))}
            </div>
          </section>
          <section className="section-band">
            <h2>Matches</h2>
            <div className="event-list">
              {matches.map((match) => (
                <article className="event-card" key={match.id}>
                  <div className="event-card-top">
                    <span className="badge">{match.matchedObjectType}</span>
                    <span className="score-badge score-signal">Match {Math.round(match.matchScore * 100)}%</span>
                  </div>
                  <p>
                    {match.targetType}: {match.targetValue}
                  </p>
                  <WatchlistMatchReason reasons={match.matchReasons} />
                </article>
              ))}
            </div>
          </section>
        </>
      ) : null}
    </div>
  );
}
