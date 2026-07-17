"use client";

import { useEffect, useState } from "react";
import { EmptyState } from "@/components/common/EmptyState";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { listSourceRegistry } from "@/lib/api/intelligence";
import { getSources } from "@/lib/api/sources";
import type { Source } from "@/types/source";

type RegistryEntry = {
  id: string;
  sourceId: string;
  sourceType: string;
  evidenceLevel: string;
  reliabilityPrior: number;
  canConfirmFacts: boolean;
  canGenerateSignals: boolean;
  requiresCorroboration: boolean;
  ingestionMethod: string;
  tosRiskLevel: string;
  confirmationScope?: string | null;
  maxClaimStatusAllowed?: string | null;
  notes?: string | null;
};

const TOS_BADGE: Record<string, string> = {
  low: "badge status-completed",
  medium: "badge status-partial",
  high: "badge status-failed",
  prohibited: "badge status-failed",
  unknown: "badge"
};

const SUPPORT_BADGE = (ok: boolean) => (ok ? "badge status-completed" : "badge");

export default function SourcesPage() {
  const [sources, setSources] = useState<Source[] | null>(null);
  const [registry, setRegistry] = useState<RegistryEntry[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  function load() {
    setError(null);
    Promise.all([getSources({ limit: 200 }), listSourceRegistry({ limit: 200 })])
      .then(([s, r]) => {
        setSources(s.items);
        setRegistry(r.items as RegistryEntry[]);
      })
      .catch((e: Error) => setError(e.message));
  }

  useEffect(load, []);

  if (error) return <ErrorState message={error} onRetry={load} />;
  if (sources === null || registry === null) return <LoadingState message="Loading sources…" />;

  const regBySource = new Map(registry.map((r) => [r.sourceId, r]));
  const seedSources = sources.filter((s) => /\[DEV SEED\]/i.test(s.name));
  const realSources = sources.filter((s) => !/\[DEV SEED\]/i.test(s.name));

  return (
    <div className="page-stack">
      <section className="page-header">
        <div>
          <h1>Sources &amp; Registry</h1>
          <p>
            Sources that the ingestion pipeline is allowed to fetch. Only sources whose registry entry says
            <strong> can confirm facts</strong> with a trusted evidence level auto-promote to extraction.
          </p>
        </div>
      </section>

      <section className="card" data-testid="sources-summary">
        <h2>Summary</h2>
        <div className="metrics-row">
          <div className="metric-tile">
            <div className="metric-value">{realSources.length}</div>
            <div className="metric-label">Real sources</div>
          </div>
          <div className="metric-tile">
            <div className="metric-value">{seedSources.length}</div>
            <div className="metric-label">Seed/dev sources</div>
          </div>
          <div className="metric-tile">
            <div className="metric-value">{registry.filter((r) => r.canConfirmFacts).length}</div>
            <div className="metric-label">Can confirm facts</div>
          </div>
          <div className="metric-tile">
            <div className="metric-value">{registry.filter((r) => r.tosRiskLevel === "prohibited").length}</div>
            <div className="metric-label">ToS-prohibited</div>
          </div>
        </div>
      </section>

      <SourceTable title="Real sources" testid="sources-real" sources={realSources} reg={regBySource} />
      <SourceTable
        title="Seed / dev sources"
        testid="sources-seed"
        sources={seedSources}
        reg={regBySource}
        note="These sources are tagged [DEV SEED]. Their data is excluded from user-facing topic reports."
      />

      {realSources.length === 0 ? (
        <EmptyState message="No real sources are registered yet. Run scripts/bootstrap_real_sources.py to seed defaults." />
      ) : null}
    </div>
  );
}

function SourceTable({
  title,
  testid,
  sources,
  reg,
  note
}: {
  title: string;
  testid: string;
  sources: Source[];
  reg: Map<string, RegistryEntry>;
  note?: string;
}) {
  if (!sources.length) return null;
  return (
    <section className="card" data-testid={testid}>
      <h2>{title} <span className="muted small">({sources.length})</span></h2>
      {note ? <p className="muted small">{note}</p> : null}
      <table className="data-table">
        <thead>
          <tr>
            <th>Name</th>
            <th>Type</th>
            <th>Ingestion</th>
            <th>Evidence level</th>
            <th>Confirms facts?</th>
            <th>ToS risk</th>
            <th>Reliability</th>
          </tr>
        </thead>
        <tbody>
          {sources.map((s) => {
            const r = reg.get(s.id);
            return (
              <tr key={s.id}>
                <td>
                  <strong>{s.name}</strong>
                  {s.url ? (
                    <div className="muted small">
                      <a href={s.url} target="_blank" rel="noreferrer">
                        {s.url}
                      </a>
                    </div>
                  ) : null}
                </td>
                <td className="small">{s.sourceType}</td>
                <td className="small">{r?.ingestionMethod ?? "—"}</td>
                <td className="small">{r?.evidenceLevel ?? "—"}</td>
                <td>
                  <span className={SUPPORT_BADGE(!!r?.canConfirmFacts)}>{r?.canConfirmFacts ? "yes" : "no"}</span>
                </td>
                <td>
                  <span className={TOS_BADGE[r?.tosRiskLevel ?? "unknown"]}>{r?.tosRiskLevel ?? "unknown"}</span>
                </td>
                <td className="small">{(r?.reliabilityPrior ?? s.reliabilityScore ?? 0)}/100</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}
