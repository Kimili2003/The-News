import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Research History",
  description:
    "Reopen research runs, review their progress, and trace completed briefs back to sources and evidence.",
  alternates: { canonical: "/topic-runs" },
  robots: { index: false, follow: false }
};

export default function TopicRunsLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
