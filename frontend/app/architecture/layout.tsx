import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "How It Works",
  description:
    "See how THENEWS combines source-aware collection, evidence extraction, RAG, and GraphRAG.",
  alternates: { canonical: "/architecture" }
};

export default function ArchitectureLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return children;
}
