import { SourceBadge } from "./SourceBadge";
import { SupportTypeBadge } from "./SupportTypeBadge";
import type { Evidence } from "@/types/evidence";

export function EvidenceCard({ evidence }: { evidence: Evidence }) {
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
          <dd>{new Date(evidence.extractedAt).toLocaleDateString()}</dd>
        </div>
      </dl>
      {evidence.url ? (
        <a className="text-button" href={evidence.url} target="_blank" rel="noreferrer">
          Open source
        </a>
      ) : null}
    </article>
  );
}

