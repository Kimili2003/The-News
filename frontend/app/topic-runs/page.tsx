"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { createTopicRunOnly, listTopicRuns, startTopicRun } from "@/lib/api/intelligence";
import { useRouter } from "next/navigation";

type Item = {
  id: string;
  topic: string;
  normalizedTopic: string;
  language: string;
  status: string;
  createdAt: string;
  finishedAt?: string | null;
  rawItemsCount: number;
  claimsCount: number;
  evidenceCount: number;
  graphNodesCount: number;
  errorMessage?: string | null;
};

const STATUS_STYLE: Record<string, string> = {
  pending: "badge status-pending",
  planning: "badge status-running",
  discovering_sources: "badge status-running",
  ingesting: "badge status-running",
  extracting: "badge status-running",
  scoring: "badge status-running",
  clustering: "badge status-running",
  building_graph: "badge status-running",
  generating_report: "badge status-running",
  evaluating: "badge status-running",
  completed: "badge status-completed",
  needs_review: "badge status-needs-review",
  partial_success: "badge status-partial",
  failed: "badge status-failed"
};

export default function TopicRunsPage() {
  const router = useRouter();
  const [items, setItems] = useState<Item[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [topic, setTopic] = useState("具身智能");
  const [creating, setCreating] = useState(false);

  function load() {
    setError(null);
    listTopicRuns({ limit: 50 })
      .then((r) => setItems(r.items as Item[]))
      .catch((e: Error) => setError(e.message));
  }

  useEffect(load, []);

  async function createAndStart() {
    const t = topic.trim();
    if (!t) return;
    setCreating(true);
    setError(null);
    try {
      const created = await createTopicRunOnly(t);
      router.push(`/topic-runs/${created.topicRun.id}?autostart=1`);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setCreating(false);
    }
  }

  return (
    <div className="page-stack">
      <section className="page-header">
        <div>
          <h1>Topic Intelligence Runs</h1>
          <p>Real-data intelligence briefs. Each run ingests live sources, extracts claims and evidence, scores them, builds an evidence graph, and produces a cited report.</p>
        </div>
      </section>

      <section className="goal-command" aria-label="Create new topic run">
        <label>
          New topic
          <input
            data-testid="topic-runs-new-topic"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            placeholder="e.g. 具身智能, embodied AI, AI export controls"
          />
        </label>
        <button data-testid="topic-runs-create" type="button" disabled={creating || !topic.trim()} onClick={createAndStart}>
          {creating ? "Creating…" : "Run Topic Intelligence"}
        </button>
      </section>

      {error ? <ErrorState message={error} onRetry={load} /> : null}
      {!error && items === null ? <LoadingState message="Loading topic runs..." /> : null}
      {!error && items?.length === 0 ? (
        <EmptyState message="No topic runs yet. Submit a topic above to start your first real-data intelligence brief." />
      ) : null}

      {items && items.length > 0 ? (
        <section className="card" data-testid="topic-runs-list">
          <table className="data-table">
            <thead>
              <tr>
                <th>Topic</th>
                <th>Status</th>
                <th>Counts</th>
                <th>Created</th>
                <th aria-label="Actions"></th>
              </tr>
            </thead>
            <tbody>
              {items.map((run) => (
                <tr key={run.id}>
                  <td>
                    <Link href={`/topic-runs/${run.id}`} className="link-primary">
                      {run.topic}
                    </Link>
                    <div className="muted small">{run.language} · {run.normalizedTopic}</div>
                  </td>
                  <td>
                    <span className={STATUS_STYLE[run.status] ?? "badge"}>{run.status.replaceAll("_", " ")}</span>
                    {run.errorMessage ? <div className="warning-text small">{run.errorMessage}</div> : null}
                  </td>
                  <td className="small">
                    raw {run.rawItemsCount} · claims {run.claimsCount} · evidence {run.evidenceCount} · graph {run.graphNodesCount} nodes
                  </td>
                  <td className="small muted">{new Date(run.createdAt).toLocaleString()}</td>
                  <td>
                    <Link href={`/topic-runs/${run.id}`} className="link-primary small">
                      View →
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ) : null}
    </div>
  );
}
