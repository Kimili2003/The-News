import { fetchJson } from "./client";
import type { Claim } from "@/types/claim";
import type { Evidence } from "@/types/evidence";

export function getEvidenceById(id: string): Promise<Evidence & { claim: Claim }> {
  return fetchJson<Evidence & { claim: Claim }>(`/api/evidence/${id}`);
}

export function getEvidenceByClaimId(claimId: string) {
  return fetchJson<{ items: Evidence[] }>("/api/evidence", { claimId });
}

