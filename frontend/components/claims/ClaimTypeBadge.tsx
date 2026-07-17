import type { ClaimType } from "@/types/common";

const LABELS: Record<ClaimType, string> = {
  verified_fact: "Verified Fact",
  reported_claim: "Reported Claim",
  community_signal: "Community Signal",
  opinion: "Opinion",
  inference: "Inference",
  prediction: "Prediction",
  disputed_claim: "Disputed Claim"
};

export function ClaimTypeBadge({ claimType }: { claimType: ClaimType }) {
  return <span className={`badge claim-type-${claimType}`}>{LABELS[claimType]}</span>;
}

