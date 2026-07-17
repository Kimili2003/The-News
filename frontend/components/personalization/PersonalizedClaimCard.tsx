import { ClaimStatusBadge } from "@/components/claims/ClaimStatusBadge";
import { ClaimTypeBadge } from "@/components/claims/ClaimTypeBadge";
import { ScoreBadge } from "@/components/common/ScoreBadge";
import { WatchlistMatchReason } from "./WatchlistMatchReason";
import type { PersonalizedClaim } from "@/types/personalization";

export function PersonalizedClaimCard({ claim }: { claim: PersonalizedClaim }) {
  return (
    <article className="claim-card personalized-card">
      <div className="claim-badges">
        <ClaimTypeBadge claimType={claim.claimType} />
        <ClaimStatusBadge status={claim.status} />
      </div>
      <p>{claim.text}</p>
      <div className="score-panel">
        <ScoreBadge label="Confidence" value={claim.confidenceScore} kind="confidence" />
        <span className="score-badge score-signal">Signal stays event-level</span>
      </div>
      {claim.warning ? <p className="warning-note">{claim.warning}</p> : null}
      <WatchlistMatchReason reasons={claim.matchReasons} />
    </article>
  );
}
