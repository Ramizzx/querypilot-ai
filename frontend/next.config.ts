import type { NextConfig } from "next";

const replay = process.env.NEXT_PUBLIC_REPLAY_ONLY === "true";
const backend = process.env.QP_BACKEND_ORIGIN ?? "http://127.0.0.1:8000";

const config: NextConfig = {
  agentRules: false,
  experimental: { agentUpgrade: false },
  output: "standalone",
  poweredByHeader: false,
  async rewrites() {
    if (replay || process.env.NEXT_PUBLIC_API_ORIGIN) return [];
    return [{ source: "/api/:path*", destination: backend + "/api/:path*" }];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
        ],
      },
    ];
  },
};

export default config;
