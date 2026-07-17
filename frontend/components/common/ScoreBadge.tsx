type ScoreKind = "confidence" | "signal";

export function ScoreBadge({ label, value, kind }: { label: string; value: number; kind: ScoreKind }) {
  return (
    <span className={`score-badge score-${kind}`} aria-label={`${label}: ${value}`}>
      <span>{label}</span>
      <strong>{Math.round(value)}</strong>
    </span>
  );
}

