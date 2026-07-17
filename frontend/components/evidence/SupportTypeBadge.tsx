import type { SupportType } from "@/types/common";

const LABELS: Record<SupportType, string> = {
  supports: "Supports",
  contradicts: "Contradicts",
  mentions: "Mentions",
  context: "Context",
  primary_evidence: "Primary Evidence",
  secondary_report: "Secondary Report"
};

export function SupportTypeBadge({ supportType }: { supportType: SupportType }) {
  return <span className={`badge support-${supportType}`}>{LABELS[supportType]}</span>;
}

