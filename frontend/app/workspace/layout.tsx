import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Analyze",
  description:
    "Collect live sources, inspect evidence roles, and build a cited intelligence brief and evidence graph.",
  alternates: { canonical: "/workspace" }
};

export default function WorkspaceLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
