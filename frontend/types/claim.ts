import type { ClaimStatus, ClaimType } from "./common";

export type EntityRef = {
  id: string;
  name: string;
  entityType: string;
  role?: string | null;
};

export type Claim = {
  id: string;
  eventId: string;
  text: string;
  claimType: ClaimType;
  status: ClaimStatus;
  confidenceScore: number;
  evidenceCount: number;
  contradictionCount: number;
  createdAt: string;
  updatedAt: string;
  entities?: EntityRef[];
};

