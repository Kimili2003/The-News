import { EmptyState } from "@/components/common/EmptyState";
import type { ReactNode } from "react";

export function PersonalizedBriefSection({ title, children, emptyMessage }: { title: string; children: ReactNode; emptyMessage: string }) {
  const hasChildren = Boolean(children);
  return (
    <section className="section-band">
      <h2>{title}</h2>
      {hasChildren ? children : <EmptyState message={emptyMessage} />}
    </section>
  );
}
