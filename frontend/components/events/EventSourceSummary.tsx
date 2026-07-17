import { SOURCE_TYPE_VALUES } from "@/types/common";
import type { SourceSummary } from "@/types/source";

export function EventSourceSummary({ sourceSummary }: { sourceSummary: SourceSummary }) {
  return (
    <section className="section-band">
      <h2>Source Summary</h2>
      <div className="source-summary">
        {SOURCE_TYPE_VALUES.map((type) => (
          <div key={type}>
            <span>{type.replace("_", " ")}</span>
            <strong>{sourceSummary[type] ?? 0}</strong>
          </div>
        ))}
      </div>
    </section>
  );
}

