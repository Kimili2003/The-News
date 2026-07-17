import type { SourceType } from "./common";
import type { Source } from "./source";

export type DataOrigin = "seed" | "fixture" | "manual" | "real_ingestion" | "real_extraction" | "review_approved" | "imported";

export type RawItemReviewStatus = "pending" | "reviewed" | "ignored" | "event_candidate_created" | "attached_to_event";

export const DATA_ORIGIN_VALUES: DataOrigin[] = ["real_ingestion", "real_extraction", "review_approved", "manual", "imported", "seed", "fixture"];

export const RAW_ITEM_REVIEW_STATUS_VALUES: RawItemReviewStatus[] = ["pending", "reviewed", "event_candidate_created", "attached_to_event", "ignored"];

export type RawItem = {
  id: string;
  sourceId: string;
  sourceType: SourceType;
  url: string;
  canonicalUrl?: string | null;
  title: string;
  snippet?: string | null;
  rawText?: string | null;
  author?: string | null;
  publishedAt?: string | null;
  fetchedAt: string;
  language: string;
  rawHash?: string | null;
  contentHash?: string | null;
  reviewStatus: RawItemReviewStatus;
  dataOrigin: DataOrigin;
  reviewedAt?: string | null;
  reviewNotes?: string | null;
  ignoredAt?: string | null;
  duplicateOfRawItemId?: string | null;
  pipelineRunId?: string | null;
  ingestionMetadata?: Record<string, unknown> | null;
  adminMetadata?: {
    dataOrigin: DataOrigin;
    isSeedOrFixture: boolean;
    sourceCanConfirmFacts?: boolean | null;
    sourceCanGenerateSignals?: boolean | null;
    classificationBoundary?: string | null;
    duplicateCandidateCount: number;
  } | null;
  createdAt: string;
  source: Source;
};

export type RawItemFilters = {
  reviewStatus?: RawItemReviewStatus;
  dataOrigin?: DataOrigin;
  sourceType?: SourceType;
  limit?: number;
  offset?: number;
};

export type RawItemsResponse = {
  items: RawItem[];
  limit: number;
  offset: number;
  total: number;
};

export type PipelineRunStatus = "queued" | "running" | "succeeded" | "failed" | "partial";

export type PipelineStepStatus = "pending" | "running" | "succeeded" | "failed" | "skipped";

export type PipelineStepLog = {
  id: string;
  runId: string;
  stepName: string;
  status: PipelineStepStatus;
  sourceId?: string | null;
  inputCount: number;
  outputCount: number;
  errorCount: number;
  message?: string | null;
  details?: Record<string, unknown> | null;
  startedAt?: string | null;
  finishedAt?: string | null;
  createdAt: string;
};

export type PipelineRun = {
  id: string;
  jobType: "fetch_sources";
  status: PipelineRunStatus;
  startedAt?: string | null;
  finishedAt?: string | null;
  sourceCount: number;
  fetchedCount: number;
  insertedCount: number;
  duplicateCount: number;
  skippedCount: number;
  failedCount: number;
  errorMessage?: string | null;
  parameters?: Record<string, unknown> | null;
  createdAt: string;
  steps: PipelineStepLog[];
};

export type PipelineRunResponse = {
  pipelineRun: PipelineRun;
};
