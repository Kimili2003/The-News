import { PersonalizedClaimCard } from "./PersonalizedClaimCard";
import type { PersonalizedClaim } from "@/types/personalization";

export function DisputedClaimCard({ claim }: { claim: PersonalizedClaim }) {
  return <PersonalizedClaimCard claim={{ ...claim, warning: claim.warning ?? "Following this entity does not resolve the dispute or upgrade confidence." }} />;
}
