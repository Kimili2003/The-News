import type { Metadata, Viewport } from "next";
import { AppShell } from "@/components/layout/AppShell";
import "./globals.css";

function getSiteUrl() {
  try {
    return new URL(process.env.NEXT_PUBLIC_SITE_URL?.trim() || "http://127.0.0.1:3000");
  } catch {
    return new URL("http://127.0.0.1:3000");
  }
}

const description =
  "Open-source evidence intelligence: collect sources, verify claims, and explore the relationships behind a topic.";

export const metadata: Metadata = {
  metadataBase: getSiteUrl(),
  applicationName: "THENEWS",
  title: {
    default: "THENEWS · Evidence Intelligence",
    template: "%s · THENEWS"
  },
  description,
  keywords: [
    "evidence intelligence",
    "GraphRAG",
    "RAG",
    "open source research",
    "claim verification",
    "knowledge graph"
  ],
  category: "technology",
  alternates: {
    canonical: "/workspace"
  },
  icons: {
    icon: "/icon.svg"
  },
  manifest: "/manifest.webmanifest",
  robots: {
    index: true,
    follow: true
  },
  openGraph: {
    title: "THENEWS · Evidence Intelligence",
    description,
    type: "website",
    images: [
      {
        url: "/og.png",
        width: 1200,
        height: 630,
        alt: "THENEWS evidence intelligence — Trace claims. See the evidence."
      }
    ]
  },
  twitter: {
    card: "summary_large_image",
    title: "THENEWS · Evidence Intelligence",
    description,
    images: ["/og.png"]
  }
};

export const viewport: Viewport = {
  colorScheme: "light",
  themeColor: "#f4f1e9"
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
