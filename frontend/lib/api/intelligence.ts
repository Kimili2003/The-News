import { fetchJson, sendJson } from "./client";
import type {
  IntelligenceGraphResponse,
  TopicRunGraphResponse,
  TopicRunReportResponse,
  TopicRunResponse,
  TopicRunStatus,
  TopicRunStatusResponse
} from "@/types/intelligence";

export function getIntelligenceGraph(goal: string, limit = 20): Promise<IntelligenceGraphResponse> {
  return fetchJson<IntelligenceGraphResponse>("/api/intelligence/graph", { goal, limit });
}

// Atomic helpers — used by the polling-aware flow below.
export function createTopicRunOnly(topic: string, sourceCategories?: string[]): Promise<TopicRunResponse> {
  return sendJson<TopicRunResponse>("/api/topic-runs", "POST", {
    topic,
    ...(sourceCategories ? { sourceCategories } : {}),
  });
}

export function listDiscoveryCategories() {
  return fetchJson<{
    items: Array<{
      key: string;
      label: string;
      sourceType: string;
      evidenceLevel?: string;
      canConfirmFacts: boolean;
      ready: boolean;
      configurationHint?: string | null;
    }>;
    realIngestionEnabled: boolean;
  }>(
    "/api/topic-runs/discovery-categories"
  );
}

export function saveTopicRun(id: string): Promise<TopicRunResponse> {
  return sendJson<TopicRunResponse>(`/api/topic-runs/${id}/save`, "POST");
}

export function startTopicRun(topicRunId: string): Promise<TopicRunResponse> {
  return sendJson<TopicRunResponse>(`/api/topic-runs/${topicRunId}/start`, "POST");
}

export function crawlTopicRun(topicRunId: string): Promise<TopicRunResponse> {
  return sendJson<TopicRunResponse>(`/api/topic-runs/${topicRunId}/crawl`, "POST");
}

export function analyzeTopicRun(topicRunId: string): Promise<TopicRunResponse> {
  return sendJson<TopicRunResponse>(`/api/topic-runs/${topicRunId}/analyze`, "POST");
}

export function cancelTopicRun(topicRunId: string): Promise<TopicRunResponse> {
  return sendJson<TopicRunResponse>(`/api/topic-runs/${topicRunId}/cancel`, "POST");
}

export type TopicRunStreamPhase = "crawl" | "analyze" | "full";

export function startTopicRunStream(
  topicRunId: string,
  phase: TopicRunStreamPhase
): Promise<{
  topicRunId: string;
  phase: TopicRunStreamPhase;
  started: boolean;
  status: TopicRunStatus;
}> {
  return sendJson(
    `/api/topic-runs/${topicRunId}/stream/start?phase=${encodeURIComponent(phase)}`,
    "POST"
  );
}

// Legacy synchronous helper kept for backwards compatibility (now used as fallback).
export async function createTopicRun(topic: string): Promise<TopicRunResponse> {
  const created = await createTopicRunOnly(topic);
  return startTopicRun(created.topicRun.id);
}

export function getTopicRunStatus(topicRunId: string): Promise<TopicRunStatusResponse> {
  return fetchJson<TopicRunStatusResponse>(`/api/topic-runs/${topicRunId}/status`);
}

export function getTopicRun(topicRunId: string): Promise<TopicRunResponse> {
  return fetchJson<TopicRunResponse>(`/api/topic-runs/${topicRunId}`);
}

export function getTopicRunGraph(topicRunId: string): Promise<TopicRunGraphResponse> {
  return fetchJson<TopicRunGraphResponse>(`/api/topic-runs/${topicRunId}/graph`);
}

export function getTopicRunReport(topicRunId: string): Promise<TopicRunReportResponse> {
  return fetchJson<TopicRunReportResponse>(`/api/topic-runs/${topicRunId}/report`);
}

export function listTopicRuns(params: { limit?: number; offset?: number } = {}) {
  return fetchJson<{ items: any[]; limit: number; offset: number; total: number }>("/api/topic-runs", params);
}

export function askTopicGraphRag(topicRunId: string, question: string) {
  return sendJson<{
    topicRunId: string;
    question: string;
    answer: string;
    citations: Array<Record<string, any>>;
    graphPaths: Array<Record<string, any>>;
    limitations: string[];
    status: string;
  }>(`/api/topic-runs/${topicRunId}/graphrag`, "POST", { question });
}

export function listSourceRegistry(params: { limit?: number; offset?: number } = {}) {
  return fetchJson<{ items: any[]; limit: number; offset: number; total: number }>("/api/source-registry", params);
}

export function listPipelineRuns(params: { limit?: number; offset?: number } = {}) {
  return fetchJson<{ items: any[]; limit: number; offset: number; total: number }>("/api/admin/pipeline-runs", params);
}
