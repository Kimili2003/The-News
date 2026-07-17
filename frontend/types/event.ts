import type { EventStatus, SourceType } from "./common";
import type { EntityRef } from "./claim";

export type EventSummary = {
  id: string;
  title: string;
  summary?: string | null;
  category?: string | null;
  status: EventStatus;
  importanceScore: number;
  confidenceScore: number;
  signalScore: number;
  firstSeenAt?: string | null;
  lastUpdatedAt?: string | null;
  claimCount: number;
  evidenceCount: number;
  sourceCount: number;
  disputedClaimCount: number;
};

export type EventDetail = {
  id: string;
  title: string;
  summary?: string | null;
  category?: string | null;
  status: EventStatus;
  importanceScore: number;
  confidenceScore: number;
  signalScore: number;
  firstSeenAt?: string | null;
  lastUpdatedAt?: string | null;
  createdAt: string;
  updatedAt: string;
  entities: EntityRef[];
  sourceSummary: Record<SourceType, number>;
};

export type RelatedEvent = {
  id: string;
  title: string;
  status: EventStatus;
  confidenceScore: number;
  signalScore: number;
  sharedEntities: EntityRef[];
};

