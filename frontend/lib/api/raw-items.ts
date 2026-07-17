import { fetchJson, sendJson } from "./client";
import type { PipelineRunResponse, RawItemFilters, RawItemsResponse } from "@/types/raw-item";

export function getRawItems(filters: RawItemFilters = {}): Promise<RawItemsResponse> {
  return fetchJson<RawItemsResponse>("/api/admin/raw-items", filters);
}

export function fetchSources(payload: { limitPerSource: number; dryRun?: boolean }): Promise<PipelineRunResponse> {
  const path = payload.dryRun ? "/api/admin/jobs/fetch-sources/dry-run" : "/api/admin/jobs/fetch-sources";
  return sendJson<PipelineRunResponse>(path, "POST", payload);
}
