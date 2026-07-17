"use client";

import { useEffect, useState } from "react";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { DisputedClaimCard } from "@/components/personalization/DisputedClaimCard";
import { EvidenceGapCard } from "@/components/personalization/EvidenceGapCard";
import { PersonalizedBriefSection } from "@/components/personalization/PersonalizedBriefSection";
import { PersonalizedEventCard } from "@/components/personalization/PersonalizedEventCard";
import { RisingSignalCard } from "@/components/personalization/RisingSignalCard";
import { WatchlistAskSuggestions } from "@/components/personalization/WatchlistAskSuggestions";
import { getPersonalizedBrief, getWatchlists } from "@/lib/api/personalization";
import type { PersonalizedBrief, Watchlist } from "@/types/personalization";

export default function PersonalizedPage() {
  const [watchlists, setWatchlists] = useState<Watchlist[]>([]);
  const [watchlistId, setWatchlistId] = useState<string | undefined>();
  const [brief, setBrief] = useState<PersonalizedBrief | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  function load(selectedId = watchlistId) {
    setLoading(true);
    setError(null);
    Promise.all([getWatchlists(), getPersonalizedBrief(selectedId)])
      .then(([watchlistResponse, briefResponse]) => {
        setWatchlists(watchlistResponse.items);
        setBrief(briefResponse);
        if (!selectedId && watchlistResponse.items[0]) {
          setWatchlistId(watchlistResponse.items[0].id);
        }
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    load();
  }, []);

  useEffect(() => {
    if (watchlistId) load(watchlistId);
  }, [watchlistId]);

  return (
    <div className="page-stack">
      <section className="page-header">
        <div>
          <h1>Personalized Brief</h1>
          <p>Evidence-backed sections ranked by declared watchlist interests.</p>
        </div>
      </section>

      <p className="safety-note">Personalization changes ranking, not evidence status.</p>

      <form className="filter-bar compact-form" aria-label="Personalized brief filters">
        <label>
          Watchlist
          <select data-testid="personalized-watchlist-filter" value={watchlistId ?? ""} onChange={(event) => setWatchlistId(event.target.value || undefined)}>
            <option value="">All stored records</option>
            {watchlists.map((watchlist) => (
              <option key={watchlist.id} value={watchlist.id}>
                {watchlist.name}
              </option>
            ))}
          </select>
        </label>
      </form>

      {loading ? <LoadingState message="Loading personalized brief..." /> : null}
      {error ? <ErrorState message={error} onRetry={() => load(watchlistId)} /> : null}
      {!loading && !error && !brief ? <EmptyState message="No personalized brief available." /> : null}

      {brief ? (
        <>
          <section className="section-band">
            <h2>Limitations</h2>
            <ul className="suggestion-list">
              {brief.limitations.map((limitation) => (
                <li key={limitation}>{limitation}</li>
              ))}
            </ul>
          </section>

          <PersonalizedBriefSection title="Confirmed Events" emptyMessage="No confirmed watchlist events found.">
            {brief.sections.confirmedEvents.length ? (
              <div className="event-list">
                {brief.sections.confirmedEvents.map((event) => (
                  <PersonalizedEventCard key={event.id} event={event} />
                ))}
              </div>
            ) : null}
          </PersonalizedBriefSection>

          <PersonalizedBriefSection title="Rising Signals" emptyMessage="No rising signals found.">
            {brief.sections.risingSignals.length ? (
              <div className="event-list">
                {brief.sections.risingSignals.map((event) => (
                  <RisingSignalCard key={event.id} event={event} />
                ))}
              </div>
            ) : null}
          </PersonalizedBriefSection>

          <PersonalizedBriefSection title="Disputed Claims" emptyMessage="No disputed matched claims found.">
            {brief.sections.disputedClaims.length ? (
              <div className="claim-list">
                {brief.sections.disputedClaims.map((claim) => (
                  <DisputedClaimCard key={claim.id} claim={claim} />
                ))}
              </div>
            ) : null}
          </PersonalizedBriefSection>

          <PersonalizedBriefSection title="EvidenceGaps" emptyMessage="No open matched EvidenceGaps found.">
            {brief.sections.evidenceGaps.length ? (
              <div className="evidence-list">
                {brief.sections.evidenceGaps.map((gap) => (
                  <EvidenceGapCard key={gap.id} gap={gap} />
                ))}
              </div>
            ) : null}
          </PersonalizedBriefSection>

          <WatchlistAskSuggestions suggestions={brief.sections.askSuggestions} />
        </>
      ) : null}
    </div>
  );
}
