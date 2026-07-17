import { WatchlistMatchReason } from "./WatchlistMatchReason";
import type { PersonalizedEvidenceGap } from "@/types/personalization";

export function EvidenceGapCard({ gap }: { gap: PersonalizedEvidenceGap }) {
  return (
    <article className="evidence-card personalized-card">
      <div className="evidence-badges">
        <span className="badge status-weak_signal">{gap.severity}</span>
        <span className="badge">{gap.status}</span>
      </div>
      <p>{gap.description}</p>
      <WatchlistMatchReason reasons={gap.matchReasons} />
    </article>
  );
}
