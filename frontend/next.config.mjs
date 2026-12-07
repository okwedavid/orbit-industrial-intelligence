/**
 * ORBIT — Next.js configuration.
 *
 * IMPORTANT: `/api/*` is proxied by a RUNTIME route handler
 * (`src/app/api/[...path]/route.ts`), not by a `rewrites()` entry.
 *
 * A `rewrites()` destination is evaluated at BUILD time and baked into the
 * build manifest. That works locally but breaks on any platform where the API
 * host is injected at deploy time (Render, Fly, Kubernetes): the compiled
 * manifest would point at the build machine's localhost. The route handler
 * reads `API_INTERNAL_URL` on every request instead, so one image works in
 * every environment.
 *
 * @type {import('next').NextConfig}
 */

const isProd = process.env.NODE_ENV === "production";

const nextConfig = {
  reactStrictMode: true,
  // `standalone` emits a self-contained server; production start is
  // `node .next/standalone/server.js`, not `next start`.
  output: "standalone",
  poweredByHeader: false,
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "SAMEORIGIN" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
          // HSTS only in production; harmless on http during local dev but
          // pointless, and it would pin localhost in dev browsers.
          ...(isProd
            ? [{ key: "Strict-Transport-Security", value: "max-age=31536000; includeSubDomains" }]
            : []),
        ],
      },
    ];
  },
};

export default nextConfig;
