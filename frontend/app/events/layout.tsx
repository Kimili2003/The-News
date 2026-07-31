import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Evidence Record",
  description: "Inspect the claims, sources, evidence, timeline, and confidence behind a record.",
  robots: { index: false, follow: false }
};

export default function EventsLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
