import { fetchJson } from "./client";
import type { Claim } from "@/types/claim";
import type { Evidence } from "@/types/evidence";
import type { ClaimStatus, ClaimType } from "@/types/common";

export function getClaimById(id: string): Promise<Claim> {
  return fetchJson<Claim>(`/api/claims/${id}`);
}

export function getClaimEvidence(id: string) {
  return fetchJson<{ claimId: string; items: Evidence[] }>(`/api/claims/${id}/evidence`);
}

export function searchClaims(query: string, filters: { claimType?: ClaimType; status?: ClaimStatus; minConfidence?: number } = {}) {
  return fetchJson<{ query: string; items: Claim[]; limit: number; offset: number; total: number }>("/api/claims/search", {
    q: query,
    ...filters
  });
}

