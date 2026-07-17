"use client";

import { useEffect, useState } from "react";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { listPipelineRuns } from "@/lib/api/intelligence";

type Step = {
  id: string;
  stepName: string;
  status: string;
  inputCount?: number | null;
  outputCount?: number | null;
  errorCount?: number | null;
  errorMessage?: string | null;
};

type Run = {
  id: string;
  pipelineType?: string;
  status: string;
  createdAt: string;
  startedAt?: string | null;
  finishedAt?: string | null;
  errorMessage?: string | null;
  steps?: Step[];
  metadata?: Record<string, any> | null;
};

const STATUS_STYLE: Record<string, string> = {
  queued: "badge",
  running: "badge status-running",
  succeeded: "badge status-completed",
  failed: "badge status-failed",
  partial: "badge status-partial"
};

export default function PipelineRunsPage() {
  const [runs, setRuns] = useState<Run[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<string | null>(null);

  function load() {
    setError(null);
    listPipelineRuns({ limit: 50 })
      .then((r) => setRuns(r.items as Run[]))
      .catch((e: Error) => setError(e.message));
  }

  useEffect(load, []);

  if (error) return <ErrorState message={error} onRetry={load} />;
  if (runs === null) return <LoadingState message="Loading pipeline runs…" />;

  return (
    <div className="page-stack">
      <section className="page-header">
        <div>
          <h1>Pipeline Runs</h1>
          <p>Ingestion, extraction, scoring, clustering, graph build, evaluation. Each entry shows step-level success/failure and policy skips.</p>
        </div>
      </section>

      {runs.length === 0 ? (
        <EmptyState message="No pipeline runs yet." />
      ) : (
        <section className="card" data-testid="pipeline-runs-table">
          <table className="data-table">
            <thead>
              <tr>
                <th>Type</th>
                <th>Status</th>
                <th>Steps</th>
                <th>Started</th>
                <th>Finished</th>
                <th aria-label="Expand"></th>
              </tr>
            </thead>
            <tbody>
              {runs.map((r) => {
                const steps = r.steps ?? [];
                const failed = steps.filter((s) => s.status === "failed" || (s.errorCount ?? 0) > 0).length;
                const skipped = steps.filter((s) => s.status === "skipped").length;
                return (
                  <>
                    <tr key={r.id}>
                      <td className="small">{r.pipelineType ?? "—"}</td>
                      <td>
                        <span className={STATUS_STYLE[r.status] ?? "badge"}>{r.status}</span>
                        {r.errorMessage ? <div className="warning-text small">{r.errorMessage}</div> : null}
                      </td>
                      <td className="small">
                        {steps.length} step(s)
                        {failed > 0 ? <span className="error-text"> · {failed} failed</span> : null}
                        {skipped > 0 ? <span className="warning-text"> · {skipped} skipped</span> : null}
                      </td>
                      <td className="small muted">{r.startedAt ? new Date(r.startedAt).toLocaleString() : "—"}</td>
                      <td className="small muted">{r.finishedAt ? new Date(r.finishedAt).toLocaleString() : "—"}</td>
                      <td>
                        <button
                          className="link-primary small"
                          onClick={() => setExpanded(expanded === r.id ? null : r.id)}
                        >
                          {expanded === r.id ? "Hide" : "Inspect"}
                        </button>
                      </td>
                    </tr>
                    {expanded === r.id ? (
                      <tr key={`${r.id}-detail`}>
                        <td colSpan={6}>
                          <div className="inspector-meta">
                            <details open>
                              <summary>Step traces ({steps.length})</summary>
                              {steps.length ? (
                                <ol className="reason-list small">
                                  {steps.map((s) => (
                                    <li key={s.id}>
                                      <strong>{s.stepName}</strong> · {s.status}
                                      {s.inputCount != null ? ` · in ${s.inputCount}` : null}
                                      {s.outputCount != null ? ` · out ${s.outputCount}` : null}
                                      {s.errorCount ? <span className="error-text"> · {s.errorCount} error(s)</span> : null}
                                      {s.errorMessage ? (
                                        <div className="error-text small">{s.errorMessage}</div>
                                      ) : null}
                                    </li>
                                  ))}
                                </ol>
                              ) : (
                                <p className="muted small">No step trace recorded.</p>
                              )}
                            </details>
                            {r.metadata ? (
                              <details>
                                <summary>Metadata</summary>
                                <pre className="small">{JSON.stringify(r.metadata, null, 2)}</pre>
                              </details>
                            ) : null}
                          </div>
                        </td>
                      </tr>
                    ) : null}
                  </>
                );
              })}
            </tbody>
          </table>
        </section>
      )}
    </div>
  );
}
