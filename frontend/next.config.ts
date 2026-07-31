import type { NextConfig } from "next";
import { safeHttpOrigin } from "./lib/safe-origin";

const backendApiUrl = (process.env.BACKEND_API_URL ?? "http://127.0.0.1:8000")
  .replace(/\/+$/, "")
  .replace(/\/api$/, "");
const isDevelopment = process.env.NODE_ENV !== "production";
const apiOrigin = safeHttpOrigin(process.env.NEXT_PUBLIC_API_BASE_URL);
const contentSecurityPolicy = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${isDevelopment ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data:",
  "font-src 'self' data:",
  `connect-src 'self' ws: wss:${apiOrigin ? ` ${apiOrigin}` : ""}`,
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'"
].join("; ");

const nextConfig: NextConfig = {
  allowedDevOrigins: ["127.0.0.1"],
  outputFileTracingRoot: process.cwd(),
  poweredByHeader: false,
  async headers() {
    return [
      {
        source: "/(.*)",
        headers: [
          { key: "Content-Security-Policy", value: contentSecurityPolicy },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          {
            key: "Permissions-Policy",
            value: "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
          }
        ]
      }
    ];
  },
  async redirects() {
    return [
      { source: "/dashboard", destination: "/collection", permanent: false },
      { source: "/intelligence", destination: "/architecture", permanent: false },
      { source: "/personalized", destination: "/collection", permanent: false },
      { source: "/raw-items", destination: "/collection", permanent: false },
      { source: "/sources", destination: "/collection", permanent: false },
      { source: "/watchlists", destination: "/collection", permanent: false },
      { source: "/watchlists/:path*", destination: "/collection", permanent: false },
      { source: "/admin/pipeline-runs", destination: "/topic-runs", permanent: false }
    ];
  },
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${backendApiUrl}/api/:path*`
      }
    ];
  }
};

export default nextConfig;
