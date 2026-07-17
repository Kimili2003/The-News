"use client";

import { useMemo } from "react";

type Item = {
  id: string;
  title: string;
  url: string;
  snippet?: string;
  sourceType: string;
  sourceName?: string | null;
  publishedAt?: string | null;
  publisher?: string | null;
  discoveryCategory?: string | null;
  evidenceRole?: {
    code: string;
    label: string;
    tone: string;
    canConfirmFacts: boolean;
    requiresCorroboration: boolean;
  } | null;
};

const ROLE_TONES: Record<string, string> = {
  primary_confirms: "#16a34a",
  engineering_activity: "#2563eb",
  reports_event: "#d97706",
  encyclopedic: "#7c3aed",
  community_signal: "#dc2626",
  unverified_context: "#64748b",
  unknown: "#94a3b8"
};

export function InsightsDashboard({ items }: { items: Item[] }) {
  const insights = useMemo(() => compute(items), [items]);
  if (!items.length) return null;

  return (
    <section className="card insights-dashboard" data-testid="workspace-insights">
      <header className="live-header">
        <h2>Live coverage</h2>
        <span className="muted small">{items.length} item{items.length === 1 ? "" : "s"} crawled</span>
      </header>

      <div className="insights-grid">
        <KPI label="Total" value={insights.total} sub="real items" />
        <KPI label="Confirmable" value={insights.confirmable} sub={`${pct(insights.confirmable, insights.total)}% can confirm facts`} tone="green" />
        <KPI label="Signal only" value={insights.signalOnly} sub={`${pct(insights.signalOnly, insights.total)}% community signal`} tone="red" />
        <KPI label="Sources" value={insights.uniqueSources} sub={`${insights.independentSources} independent`} tone="blue" />
        <KPI label="Publishers" value={insights.uniquePublishers} sub="distinct outlets" />
      </div>

      <div className="insights-charts">
        <div className="chart-block">
          <h3>Role distribution</h3>
          <RoleBar buckets={insights.roleBuckets} total={insights.total} />
        </div>
        <div className="chart-block">
          <h3>Source coverage</h3>
          <CategoryBar buckets={insights.categoryBuckets} total={insights.total} />
        </div>
      </div>

      <div className="insights-charts">
        <div className="chart-block">
          <h3>Publish dates</h3>
          <Histogram bins={insights.dateBins} />
        </div>
        <div className="chart-block">
          <h3>Top publishers</h3>
          <PublisherList publishers={insights.topPublishers} />
        </div>
      </div>
    </section>
  );
}

function KPI({ label, value, sub, tone }: { label: string; value: number | string; sub?: string; tone?: "green" | "red" | "blue" }) {
  return (
    <div className={`kpi ${tone ? `kpi-${tone}` : ""}`}>
      <div className="kpi-value">{value}</div>
      <div className="kpi-label">{label}</div>
      {sub ? <div className="kpi-sub small muted">{sub}</div> : null}
    </div>
  );
}

function RoleBar({ buckets, total }: { buckets: Record<string, number>; total: number }) {
  const entries = Object.entries(buckets).sort((a, b) => b[1] - a[1]);
  return (
    <div className="role-bar">
      <div className="role-bar-track">
        {entries.map(([code, n]) => {
          const w = (n / total) * 100;
          if (w < 0.5) return null;
          return (
            <div
              key={code}
              className="role-bar-seg"
              style={{ width: `${w}%`, backgroundColor: ROLE_TONES[code] ?? "#94a3b8" }}
              title={`${code}: ${n} item(s) (${w.toFixed(0)}%)`}
            />
          );
        })}
      </div>
      <ul className="role-bar-legend">
        {entries.map(([code, n]) => (
          <li key={code}>
            <span className="role-bar-dot" style={{ backgroundColor: ROLE_TONES[code] ?? "#94a3b8" }} />
            <span className="role-bar-name">{code.replaceAll("_", " ")}</span>
            <span className="muted">{n}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function CategoryBar({ buckets, total }: { buckets: Record<string, number>; total: number }) {
  const entries = Object.entries(buckets).sort((a, b) => b[1] - a[1]).slice(0, 10);
  if (!entries.length) return <p className="muted small">No category data.</p>;
  const max = entries[0][1];
  return (
    <ul className="cat-bars">
      {entries.map(([cat, n]) => (
        <li key={cat}>
          <div className="cat-row">
            <span className="cat-name">{cat.replaceAll("_", " ")}</span>
            <span className="muted small">{n}</span>
          </div>
          <div className="cat-bar-track">
            <div className="cat-bar-fill" style={{ width: `${(n / max) * 100}%` }} />
          </div>
        </li>
      ))}
    </ul>
  );
}

function Histogram({ bins }: { bins: Array<{ key: string; count: number }> }) {
  if (!bins.length) return <p className="muted small">No publish dates.</p>;
  const max = Math.max(...bins.map((b) => b.count));
  return (
    <div className="histogram">
      {bins.map((b) => {
        const h = max > 0 ? Math.max(2, (b.count / max) * 60) : 2;
        return (
          <div key={b.key} className="hist-col" title={`${b.key}: ${b.count}`}>
            <div className="hist-bar" style={{ height: `${h}px` }} />
            <div className="hist-label small muted">{b.key.slice(2)}</div>
          </div>
        );
      })}
    </div>
  );
}

function PublisherList({ publishers }: { publishers: Array<{ name: string; count: number }> }) {
  if (!publishers.length) return <p className="muted small">No publisher info.</p>;
  return (
    <ul className="publisher-list small">
      {publishers.map((p) => (
        <li key={p.name}>
          <span>{p.name}</span>
          <span className="muted">{p.count}</span>
        </li>
      ))}
    </ul>
  );
}

function pct(part: number, total: number) {
  if (!total) return 0;
  return Math.round((part / total) * 100);
}

function compute(items: Item[]) {
  const total = items.length;
  let confirmable = 0;
  let signalOnly = 0;
  const roleBuckets: Record<string, number> = {};
  const categoryBuckets: Record<string, number> = {};
  const sources = new Set<string>();
  const independentSources = new Set<string>();
  const publishers = new Map<string, number>();
  const monthBins = new Map<string, number>();

  for (const it of items) {
    const role = it.evidenceRole;
    if (role) {
      roleBuckets[role.code] = (roleBuckets[role.code] ?? 0) + 1;
      if (role.canConfirmFacts) confirmable++;
      if (role.code === "community_signal") signalOnly++;
    }
    const cat = it.discoveryCategory || it.sourceType || "unknown";
    categoryBuckets[cat] = (categoryBuckets[cat] ?? 0) + 1;
    if (it.sourceName) {
      sources.add(it.sourceName);
      if (role?.canConfirmFacts) independentSources.add(it.sourceName);
    }
    // Publisher: prefer publisher metadata; else derive from URL host or sourceName
    const pubKey = it.publisher || hostnameOf(it.url) || it.sourceName?.replace("[DISCOVERY] ", "") || "unknown";
    publishers.set(pubKey, (publishers.get(pubKey) ?? 0) + 1);

    if (it.publishedAt) {
      const d = new Date(it.publishedAt);
      if (!isNaN(d.getTime())) {
        const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
        monthBins.set(key, (monthBins.get(key) ?? 0) + 1);
      }
    }
  }

  const topPublishers = Array.from(publishers.entries())
    .map(([name, count]) => ({ name, count }))
    .sort((a, b) => b.count - a.count)
    .slice(0, 8);

  // Build last-12-months bins, even if zero
  const now = new Date();
  const dateBins: Array<{ key: string; count: number }> = [];
  for (let i = 11; i >= 0; i--) {
    const d = new Date(now.getFullYear(), now.getMonth() - i, 1);
    const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
    dateBins.push({ key, count: monthBins.get(key) ?? 0 });
  }

  return {
    total,
    confirmable,
    signalOnly,
    uniqueSources: sources.size,
    independentSources: independentSources.size,
    uniquePublishers: publishers.size,
    roleBuckets,
    categoryBuckets,
    dateBins,
    topPublishers
  };
}

function hostnameOf(url: string): string | null {
  try {
    const u = new URL(url);
    return u.hostname.replace(/^www\./, "");
  } catch {
    return null;
  }
}
