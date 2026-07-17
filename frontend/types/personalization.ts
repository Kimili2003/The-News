import type { ClaimStatus, ClaimType, EventStatus, SourceType } from "./common";

export type WatchlistTargetType =
  | "entity"
  | "company"
  | "person"
  | "technology"
  | "policy"
  | "paper"
  | "lab"
  | "topic"
  | "region"
  | "source"
  | "product"
  | "model"
  | "repo"
  | "organization";

export type WatchlistMatchMode = "exact" | "alias" | "semantic" | "source" | "entity_graph" | "topic_keyword";

export type Watchlist = {
  id: string;
  userId: string;
  name: string;
  description: string | null;
  createdAt: string;
  updatedAt: string;
  itemCount: number;
};

export type WatchlistItem = {
  id: string;
  watchlistId: string;
  targetType: WatchlistTargetType;
  targetValue: string;
  matchMode: WatchlistMatchMode;
  targetEntityId: string | null;
  targetSourceId: string | null;
  createdAt: string;
  updatedAt: string;
};

export type WatchlistMatch = {
  id: string;
  watchlistItemId: string;
  targetType: WatchlistTargetType;
  targetValue: string;
  matchedObjectType: "event" | "claim" | "evidence" | "entity" | "source";
  matchedObjectId: string;
  matchMode: WatchlistMatchMode;
  matchScore: number;
  matchReasons: string[];
};

export type PersonalizedEvent = {
  id: string;
  title: string;
  summary: string | null;
  category?: string | null;
  status: EventStatus;
  confidenceScore: number;
  signalScore: number;
  evidenceCount?: number;
  claimCount?: number;
  sourceCount?: number;
  disputedClaimCount?: number;
  matchReasons?: string[];
  evidenceStatusNote?: string;
  warning?: string;
};

export type PersonalizedClaim = {
  id: string;
  eventId: string;
  text: string;
  claimType: ClaimType;
  status: ClaimStatus;
  confidenceScore: number;
  evidenceCount: number;
  contradictionCount: number;
  matchReasons?: string[];
  warning?: string;
};

export type PersonalizedEvidenceGap = {
  id: string;
  claimId: string;
  gapType?: string;
  description: string;
  severity: "low" | "medium" | "high" | "blocking";
  status: "open" | "resolved" | "waived";
  matchReasons?: string[];
};

export type AskSuggestion = {
  question: string;
  claimId?: string;
  watchlistId?: string | null;
};

export type PersonalizedBrief = {
  watchlistId: string | null;
  generatedAt: string;
  sections: {
    confirmedEvents: PersonalizedEvent[];
    risingSignals: PersonalizedEvent[];
    disputedClaims: PersonalizedClaim[];
    developingEvents: PersonalizedEvent[];
    evidenceGaps: PersonalizedEvidenceGap[];
    entityUpdates: Array<Record<string, unknown>>;
    sourceUpdates: Array<Record<string, unknown>>;
    askSuggestions: AskSuggestion[];
  };
  limitations: string[];
  filtersApplied: {
    sourceTypes?: SourceType[];
    [key: string]: unknown;
  };
};
