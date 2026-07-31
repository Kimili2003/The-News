import { SourceBadge } from "./SourceBadge";
import { SupportTypeBadge } from "./SupportTypeBadge";
import { safeExternalUrl } from "@/lib/safe-url";
import type { Evidence } from "@/types/evidence";

export function EvidenceCard({ evidence }: { evidence: Evidence }) {
  const sourceUrl = safeExternalUrl(evidence.url);
  const extractedAt = new Date(evidence.extractedAt);
  const extractedLabel = Number.isNaN(extractedAt.getTime())
    ? "Date unavailable"
    : extractedAt.toLocaleDateString();

  return (
    <article className="evidence-card">
      <div className="evidence-badges">
        <SupportTypeBadge supportType={evidence.supportType} />
        <SourceBadge source={evidence.source} />
      </div>
      <p>{evidence.evidenceText ?? "No evidence text available."}</p>
      <dl className="evidence-meta">
        <div>
          <dt>Source Reliability</dt>
          <dd>{Math.round(evidence.sourceReliabilityScore)}</dd>
        </div>
        <div>
          <dt>Extracted</dt>
          <dd>{extractedLabel}</dd>
        </div>
      </dl>
      {sourceUrl ? (
        <a className="text-button" href={sourceUrl} target="_blank" rel="noopener noreferrer">
          Open source<span className="sr-only"> in a new tab</span>
        </a>
      ) : null}
    </article>
  );
}
