import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Collection",
  description:
    "Browse evidence-backed events, claims, confidence scores, signals, and disputes from completed research.",
  alternates: { canonical: "/collection" },
  robots: { index: false, follow: false }
};

export default function CollectionLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
