import { fetchJson } from "./client";
import type { SourceType } from "@/types/common";
import type { Source } from "@/types/source";

export function getSources(filters: { sourceType?: SourceType; minReliability?: number; limit?: number; offset?: number } = {}) {
  return fetchJson<{ items: Source[]; limit: number; offset: number; total: number }>("/api/sources", filters);
}

export function getSourceById(id: string) {
  return fetchJson<{ source: Source }>(`/api/sources/${id}`);
}

