import type { ClaimStatus } from "@/types/common";

export function ClaimStatusBadge({ status }: { status: ClaimStatus }) {
  return <span className={`badge claim-status-${status}`}>{status.replace("_", " ")}</span>;
}

