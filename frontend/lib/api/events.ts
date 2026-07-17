import { fetchJson } from "./client";
import type { Claim } from "@/types/claim";
import type { EventDetail, EventSummary, RelatedEvent } from "@/types/event";
import type { Evidence } from "@/types/evidence";
import type { TimelineItem } from "@/types/timeline";
import type { EventStatus, SourceType } from "@/types/common";

export type EventFilters = {
  status?: EventStatus;
  minConfidence?: number;
  minSignal?: number;
  category?: string;
  sourceType?: SourceType;
  limit?: number;
  offset?: number;
};

export type EventsResponse = {
  items: EventSummary[];
  limit: number;
  offset: number;
  total: number;
};

export function getEvents(filters: EventFilters = {}): Promise<EventsResponse> {
  return fetchJson<EventsResponse>("/api/events", filters);
}

export function getEventById(id: string): Promise<EventDetail> {
  return fetchJson<EventDetail>(`/api/events/${id}`);
}

export function getEventClaims(id: string, filters: { claimType?: string; status?: string; minConfidence?: number } = {}) {
  return fetchJson<{ eventId: string; items: Claim[] }>(`/api/events/${id}/claims`, filters);
}

export function getEventEvidence(id: string) {
  return fetchJson<{ eventId: string; items: Evidence[] }>(`/api/events/${id}/evidence`);
}

export function getEventTimeline(id: string) {
  return fetchJson<{ eventId: string; items: TimelineItem[] }>(`/api/events/${id}/timeline`);
}

export function getRelatedEvents(id: string) {
  return fetchJson<{ eventId: string; items: RelatedEvent[] }>(`/api/events/${id}/related`);
}

