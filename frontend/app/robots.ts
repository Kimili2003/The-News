import type { MetadataRoute } from "next";

export default function robots(): MetadataRoute.Robots {
  return {
    rules: {
      userAgent: "*",
      allow: ["/workspace", "/architecture"],
      disallow: ["/api/", "/collection", "/events/", "/topic-runs"]
    }
  };
}
