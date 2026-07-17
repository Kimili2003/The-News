import { ScoreBadge } from "@/components/common/ScoreBadge";

export function EventScorePanel({ confidenceScore, signalScore }: { confidenceScore: number; signalScore: number }) {
  return (
    <div className="score-panel" aria-label="Separate event scores">
      <ScoreBadge label="Confidence Score" value={confidenceScore} kind="confidence" />
      <ScoreBadge label="Signal Score" value={signalScore} kind="signal" />
    </div>
  );
}

