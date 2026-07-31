import type { SourceType } from "./common";

export type TopicRunStatus =
  | "pending"
  | "planning"
  | "discovering_sources"
  | "ingesting"
  | "extracting"
  | "scoring"
  | "clustering"
  | "building_graph"
  | "generating_report"
  | "evaluating"
  | "needs_review"
  | "completed"
  | "failed"
  | "cancelled"
  | "partial_success";

export type IntelligenceNodeType = "goal" | "topic" | "event" | "claim" | "evidence" | "source" | "raw_item" | "entity" | "evidence_gap";

export type IntelligenceGraphNode = {
  id: string;
  nodeType: IntelligenceNodeType;
  label: string;
  refId?: string | null;
  description?: string | null;
  status?: string | null;
  score?: number | null;
  sourceType?: SourceType | null;
  url?: string | null;
  metadata: Record<string, unknown>;
};

export type IntelligenceGraphEdge = {
  id: string;
  source: string;
  target: string;
  edgeType: string;
  label: string;
  strength: number;
  explanation: string;
};

export type IntelligenceGraphSummary = {
  matchedEvents: number;
  matchedClaims: number;
  matchedRawItems: number;
  matchedSources: number;
  relationshipCount: number;
  limitations: string[];
};

export type IntelligenceGraphResponse = {
  goal: string;
  summary: IntelligenceGraphSummary;
  nodes: IntelligenceGraphNode[];
  edges: IntelligenceGraphEdge[];
  suggestedQuestions: string[];
};

export type QueryPlanItem = {
  id: string;
  topicRunId: string;
  originalQuery: string;
  normalizedQuery: string;
  expandedQueries: string[];
  languageVariants: string[];
  entityHints: string[];
  topicCategory?: string | null;
  createdAt: string;
  metadata?: Record<string, unknown> | null;
};

export type SourcePlanItem = {
  id: string;
  topicRunId: string;
  allowedSourceIds: string[];
  blockedSourceIds: string[];
  sourceTypes: string[];
  policyReasons: Record<string, { sourceName?: string; decision?: string; reason?: string }>;
  createdAt: string;
  metadata?: Record<string, unknown> | null;
};

export type IntelligenceReportItem = {
  id: string;
  topicRunId: string;
  title: string;
  executiveSummary: string;
  confirmedFindings: Array<Record<string, unknown>>;
  reportedClaims: Array<Record<string, unknown>>;
  communitySignals: Array<Record<string, unknown>>;
  disputedPoints: Array<Record<string, unknown>>;
  evidenceGaps: Array<Record<string, unknown>>;
  keyEntities: Array<Record<string, unknown>>;
  timelineSummary: Array<Record<string, unknown>>;
  graphSummary: Record<string, unknown>;
  sourceSummary: Array<Record<string, unknown>>;
  confidenceSummary: Record<string, unknown>;
  signalSummary: Record<string, unknown>;
  limitations: string[];
  citations: Array<Record<string, unknown>>;
  createdAt: string;
  metadata?: Record<string, unknown> | null;
};

export type TopicGraphNode = {
  id: string;
  type: string;
  label: string;
  ref_id?: string;
  confidence_score?: number | null;
  signal_score?: number | null;
  status?: string | null;
  [key: string]: unknown;
};

export type TopicGraphEdge = {
  id: string;
  type: string;
  source: string;
  target: string;
  support_type?: string;
  confidence?: number;
  [key: string]: unknown;
};

export type TopicGraphView = {
  id: string;
  topicRunId: string;
  graphBuildRunId?: string | null;
  nodes: TopicGraphNode[];
  edges: TopicGraphEdge[];
  layout?: Record<string, unknown> | null;
  createdAt: string;
};

export type TopicRunItem = {
  id: string;
  userId?: string | null;
  topic: string;
  normalizedTopic: string;
  language: string;
  status: TopicRunStatus;
  createdAt: string;
  startedAt?: string | null;
  finishedAt?: string | null;
  queryPlanId?: string | null;
  sourcePlanId?: string | null;
  rawItemsCount: number;
  claimsCount: number;
  evidenceCount: number;
  eventsCount: number;
  graphNodesCount: number;
  graphEdgesCount: number;
  finalReportId?: string | null;
  errorMessage?: string | null;
  metadata?: Record<string, unknown> | null;
  queryPlan?: QueryPlanItem | null;
  sourcePlan?: SourcePlanItem | null;
};

export type TopicRunResponse = {
  topicRun: TopicRunItem;
};

export type TopicRunGraphResponse = {
  topicRunId: string;
  graph: TopicGraphView;
};

export type TopicRunReportResponse = {
  topicRunId: string;
  report: IntelligenceReportItem;
};

export type TopicRunStageEntry = {
  stage: string;
  status: string;
  message?: string | null;
  details?: Record<string, unknown> | null;
  at?: string | null;
};

export type TopicRunCounts = {
  rawItems: number;
  events: number;
  claims: number;
  evidence: number;
  graphNodes: number;
  graphEdges: number;
};

export type TopicRunProgress = {
  phase: string;
  stage: string;
  percent: number;
  message: string;
  elapsedSeconds?: number;
  counts?: Partial<TopicRunCounts>;
  details?: Record<string, unknown>;
  updatedAt?: string;
};

export type TopicRunStatusResponse = {
  topicRunId: string;
  status: TopicRunStatus;
  stages: TopicRunStageEntry[];
  progress?: TopicRunProgress | null;
  counts: TopicRunCounts;
  errors: string[];
  warnings: string[];
};
