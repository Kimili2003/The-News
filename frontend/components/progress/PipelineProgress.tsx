"use client";

import { useEffect, useMemo, useState } from "react";
import type { TopicRunCounts, TopicRunProgress, TopicRunStageEntry } from "@/types/intelligence";

type ProgressPhase = "crawl" | "analyze" | "full";

type PipelineProgressProps = {
  phase: ProgressPhase;
  active: boolean;
  complete?: boolean;
  failed?: boolean;
  cancelled?: boolean;
  stages: TopicRunStageEntry[];
  counts: TopicRunCounts;
  progress?: TopicRunProgress | null;
  startedAt?: number | string | null;
  finishedAt?: number | string | null;
  title?: string;
  connectionState?: "idle" | "connecting" | "connected" | "reconnecting" | "closed";
  interrupted?: boolean;
};

type StageDefinition = {
  id: string;
  label: string;
  description: string;
  aliases: string[];
};

const CRAWL_STAGES: StageDefinition[] = [
  {
    id: "plan",
    label: "Plan",
    description: "Expanding the topic into focused searches",
    aliases: ["planning", "source_planning", "discovering_sources"]
  },
  {
    id: "collect",
    label: "Collect",
    description: "Reading eligible sources and removing duplicates",
    aliases: ["ingestion", "discovery"]
  },
  {
    id: "review",
    label: "Review",
    description: "Classifying source roles and policy checks",
    aliases: ["crawl"]
  }
];

const ANALYSIS_STAGES: StageDefinition[] = [
  {
    id: "extract",
    label: "Extract",
    description: "Turning source passages into atomic claims",
    aliases: ["extraction", "auto_review", "candidate_event_seed", "auto_approve_review"]
  },
  {
    id: "score",
    label: "Score",
    description: "Separating confidence from activity signals",
    aliases: ["scoring"]
  },
  {
    id: "connect",
    label: "Connect",
    description: "Clustering events and building graph links",
    aliases: ["clustering", "graph", "graph_build", "building_graph"]
  },
  {
    id: "brief",
    label: "Brief",
    description: "Writing the cited brief and checking quality",
    aliases: ["report", "generating_report", "evaluation", "completed"]
  }
];

const ACTIVITY_COPY: Record<string, string> = {
  plan: "Forming precise queries and choosing useful source categories.",
  collect: "Sources are being fetched in parallel. New items appear as they arrive.",
  review: "Checking provenance and deciding what can confirm a fact.",
  extract: "Reading collected material and isolating verifiable claims.",
  score: "Comparing evidence strength, disagreement, and independent support.",
  connect: "Linking topics, events, claims, evidence, entities, and sources.",
  brief: "Assembling the final answer with citations and visible evidence gaps."
};

const DONE_STATUSES = new Set(["succeeded", "completed", "skipped"]);
const ACTIVE_STATUSES = new Set(["started", "running", "in_progress"]);
const CONNECTION_LABELS = {
  idle: "Waiting",
  connecting: "Connecting",
  connected: "Live",
  reconnecting: "Reconnecting",
  closed: "Finished"
} as const;

function toMillis(value?: number | string | null) {
  if (typeof value === "number") return value;
  if (typeof value === "string") {
    const parsed = Date.parse(value);
    return Number.isNaN(parsed) ? null : parsed;
  }
  return null;
}

function formatElapsed(milliseconds: number) {
  const totalSeconds = Math.max(0, Math.floor(milliseconds / 1000));
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return minutes ? `${minutes}m ${String(seconds).padStart(2, "0")}s` : `${seconds}s`;
}

function findStageEntry(definition: StageDefinition, entries: TopicRunStageEntry[]) {
  return [...entries].reverse().find((entry) => definition.aliases.includes(entry.stage));
}

export function PipelineProgress({
  phase,
  active,
  complete = false,
  failed = false,
  cancelled = false,
  stages,
  counts,
  progress,
  startedAt,
  finishedAt,
  title,
  connectionState,
  interrupted = false
}: PipelineProgressProps) {
  const definitions = phase === "crawl" ? CRAWL_STAGES : phase === "analyze" ? ANALYSIS_STAGES : [...CRAWL_STAGES, ...ANALYSIS_STAGES];
  const firstReportedAt = stages.find((entry) => entry.at)?.at ?? null;
  const [mountedAt] = useState(() => Date.now());
  const startTime = toMillis(startedAt) ?? toMillis(firstReportedAt) ?? mountedAt;
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [active]);

  const snapshots = useMemo(() => {
    const entries = definitions.map((definition) => ({
      definition,
      entry: findStageEntry(definition, stages)
    }));
    let latestTouched = -1;
    entries.forEach(({ entry }, index) => {
      if (entry) latestTouched = index;
    });

    let firstIncomplete = entries.findIndex(({ entry }) => !entry || !DONE_STATUSES.has(entry.status));
    if (firstIncomplete === -1) firstIncomplete = entries.length - 1;

    return entries.map(({ definition, entry }, index) => {
      const explicitDone = entry ? DONE_STATUSES.has(entry.status) : false;
      const inferredDone = index < latestTouched && !entry;
      const isFailed = entry?.status === "failed";
      const explicitActive = entry ? ACTIVE_STATUSES.has(entry.status) : false;
      const isActive = !complete && !failed && !cancelled && active && (explicitActive || index === firstIncomplete);
      return {
        definition,
        entry,
        done: complete || explicitDone || inferredDone,
        failed: isFailed,
        active: isActive
      };
    });
  }, [active, cancelled, complete, definitions, failed, stages]);

  const completedCount = snapshots.filter((snapshot) => snapshot.done).length;
  const hasActive = snapshots.some((snapshot) => snapshot.active);
  const inferredPercentage = Math.round(
    ((completedCount + (hasActive ? 0.45 : 0)) / snapshots.length) * 100
  );
  const percentage = complete
    ? 100
    : progress
      ? Math.min(99, Math.max(0, Math.round(progress.percent)))
      : Math.min(94, Math.max(6, inferredPercentage));
  const current = snapshots.find((snapshot) => snapshot.active) ?? snapshots.find((snapshot) => !snapshot.done) ?? snapshots.at(-1);
  const defaultTitle = phase === "crawl" ? "Collecting evidence" : phase === "analyze" ? "Analyzing the collection" : "Building your intelligence brief";
  const finishedTime = toMillis(finishedAt);
  const elapsedMilliseconds =
    !active && finishedTime !== null
      ? Math.max(0, finishedTime - startTime)
      : !active && typeof progress?.elapsedSeconds === "number"
      ? progress.elapsedSeconds * 1000
      : now - startTime;
  const activityMessage =
    progress?.message || ACTIVITY_COPY[current?.definition.id ?? "plan"];

  return (
    <section
      className={`pipeline-progress ${failed ? "pipeline-progress-failed" : ""} ${cancelled ? "pipeline-progress-cancelled" : ""}`}
      data-testid="pipeline-progress"
    >
      <span className="sr-only" role="status" aria-live="polite">
        {`${percentage}% complete. ${activityMessage}`}
      </span>
      <header className="pipeline-progress-header">
        <div>
          <div className="pipeline-progress-kicker">
            <div className="eyebrow">{complete ? "Complete" : failed ? "Needs attention" : cancelled ? "Cancelled" : "Live progress"}</div>
            {connectionState && connectionState !== "idle" ? (
              <span
                className={`pipeline-connection is-${connectionState}`}
                data-testid="pipeline-connection"
              >
                {CONNECTION_LABELS[connectionState]}
              </span>
            ) : null}
          </div>
          <h2>{title ?? defaultTitle}</h2>
          <p>
            {complete
              ? phase === "crawl"
                ? "The source collection is ready to review."
                : "The evidence brief and graph are ready to explore."
              : failed
                ? "The run stopped before every stage completed."
                : cancelled
                  ? "The run was cancelled. Completed work remains visible in History."
                : activityMessage}
          </p>
        </div>
        <div
          className="pipeline-clock"
          aria-label={
            interrupted
              ? "Duration unavailable because the run was interrupted"
              : `Elapsed time ${formatElapsed(elapsedMilliseconds)}`
          }
        >
          <span>{active ? "Elapsed" : "Duration"}</span>
          <strong>{interrupted ? "Interrupted" : formatElapsed(elapsedMilliseconds)}</strong>
        </div>
      </header>

      <div
        className="pipeline-track"
        role="progressbar"
        aria-label="Pipeline completion"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percentage}
      >
        <span style={{ width: `${percentage}%` }} />
      </div>

      <ol className="pipeline-steps">
        {snapshots.map(({ definition, entry, done, active: isActive, failed: isFailed }, index) => (
          <li className={done ? "is-done" : isFailed ? "is-failed" : isActive ? "is-active" : ""} key={definition.id}>
            <span className="pipeline-step-marker" aria-hidden="true">{done ? "✓" : isFailed ? "!" : index + 1}</span>
            <div>
              <strong>{definition.label}</strong>
              <span>{entry?.message || definition.description}</span>
            </div>
          </li>
        ))}
      </ol>

      <dl className="pipeline-counts">
        <div>
          <dt>Sources found</dt>
          <dd>{counts.rawItems}</dd>
        </div>
        <div>
          <dt>Claims</dt>
          <dd>{counts.claims}</dd>
        </div>
        <div>
          <dt>Evidence</dt>
          <dd>{counts.evidence}</dd>
        </div>
        <div>
          <dt>Connections</dt>
          <dd>{counts.graphEdges}</dd>
        </div>
      </dl>
    </section>
  );
}
