import type { Source } from "@/types/source";

export function SourceBadge({ source }: { source: Source }) {
  return (
    <span className={`badge source-${source.sourceType}`}>
      {source.name} · {source.sourceType}
    </span>
  );
}

