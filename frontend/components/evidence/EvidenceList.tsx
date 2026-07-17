import { EmptyState } from "@/components/common/EmptyState";
import { EvidenceCard } from "./EvidenceCard";
import type { Evidence } from "@/types/evidence";

export function EvidenceList({ evidence }: { evidence: Evidence[] }) {
  if (evidence.length === 0) return <EmptyState message="No evidence records found." />;
  return (
    <div className="evidence-list">
      {evidence.map((item) => (
        <EvidenceCard key={item.id} evidence={item} />
      ))}
    </div>
  );
}

