import { ScoreBadge } from "@/components/common/ScoreBadge";
import { ClaimStatusBadge } from "./ClaimStatusBadge";
import { ClaimTypeBadge } from "./ClaimTypeBadge";
import type { Claim } from "@/types/claim";

export function ClaimCard({ claim }: { claim: Claim }) {
  return (
    <article className="claim-card">
      <div className="claim-badges">
        <ClaimTypeBadge claimType={claim.claimType} />
        <ClaimStatusBadge status={claim.status} />
      </div>
      {claim.claimType === "community_signal" ? (
        <p className="notice">Community signal — not confirmed fact.</p>
      ) : null}
      <p className="claim-text">{claim.text}</p>
      <div className="claim-footer">
        <ScoreBadge label="Confidence Score" value={claim.confidenceScore} kind="confidence" />
        <span>Evidence {claim.evidenceCount}</span>
        <span>Contradictions {claim.contradictionCount}</span>
      </div>
    </article>
  );
}

