import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "THENEWS · Evidence Intelligence",
    short_name: "THENEWS",
    description:
      "Collect sources, verify claims, and explore the evidence graph behind a topic.",
    start_url: "/workspace",
    display: "standalone",
    background_color: "#f4f1e9",
    theme_color: "#17221e",
    icons: [
      {
        src: "/icon.svg",
        sizes: "any",
        type: "image/svg+xml"
      }
    ]
  };
}
