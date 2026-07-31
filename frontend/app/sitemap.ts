import type { MetadataRoute } from "next";

function siteUrl() {
  const configured = process.env.NEXT_PUBLIC_SITE_URL?.trim();
  try {
    return new URL(configured || "http://127.0.0.1:3000");
  } catch {
    return new URL("http://127.0.0.1:3000");
  }
}

export default function sitemap(): MetadataRoute.Sitemap {
  const base = siteUrl();
  return ["/workspace", "/architecture"].map((path) => ({
    url: new URL(path, base).toString(),
    changeFrequency: path === "/architecture" ? "monthly" : "weekly",
    priority: path === "/workspace" ? 1 : 0.7
  }));
}
