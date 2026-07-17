import { EmptyState } from "@/components/common/EmptyState";
import { ClaimCard } from "./ClaimCard";
import type { Claim } from "@/types/claim";
import type { ClaimType } from "@/types/common";

const GROUPS: Array<{ type: ClaimType; title: string }> = [
  { type: "verified_fact", title: "Verified Facts" },
  { type: "reported_claim", title: "Reported Claims" },
  { type: "community_signal", title: "Community Signals" },
  { type: "opinion", title: "Opinions" },
  { type: "inference", title: "Inferences" },
  { type: "prediction", title: "Predictions" },
  { type: "disputed_claim", title: "Disputed Claims" }
];

export function ClaimList({ claims }: { claims: Claim[] }) {
  if (claims.length === 0) return <EmptyState message="No claims found for this event." />;

  return (
    <div className="claim-groups">
      {GROUPS.map(({ type, title }) => {
        const items = claims.filter((claim) => claim.claimType === type);
        return (
          <section className="claim-section" key={type}>
            <h3>{title}</h3>
            {type === "community_signal" ? <p className="muted">Community signals are not confirmed facts.</p> : null}
            {items.length === 0 ? (
              <EmptyState message={`No ${title.toLowerCase()} found.`} />
            ) : (
              <div className="claim-list">
                {items.map((claim) => (
                  <ClaimCard key={claim.id} claim={claim} />
                ))}
              </div>
            )}
          </section>
        );
      })}
    </div>
  );
}

