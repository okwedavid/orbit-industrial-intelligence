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

/**
 * Frame policy.
 *
 * A hosted preview renders the app inside an <iframe> served from a different
 * origin, and `X-Frame-Options: SAMEORIGIN` makes the browser refuse to render
 * it — the server answers 200 and the user still sees a blank pane. That is a
 * silent failure, so the policy is explicit and overridable:
 *
 *   FRAME_ANCESTORS="*"        allow embedding anywhere (previews, demo links)
 *   FRAME_ANCESTORS="self"     same-origin only (default, correct for production)
 *   FRAME_ANCESTORS="https://a.example https://b.example"
 *                              an explicit allow-list
 *
 * `X-Frame-Options` is omitted when an allow-list is configured, because its
 * `ALLOW-FROM` directive is dead in every current browser and it would
 * otherwise override `frame-ancestors` with the stricter `SAMEORIGIN`.
 */
const frameAncestors = (process.env.FRAME_ANCESTORS || "self").trim();

function frameHeaders() {
  if (frameAncestors === "*") {
    return [{ key: "Content-Security-Policy", value: "frame-ancestors *" }];
  }
  if (frameAncestors === "self") {
    return [
      { key: "X-Frame-Options", value: "SAMEORIGIN" },
      { key: "Content-Security-Policy", value: "frame-ancestors 'self'" },
    ];
  }
  return [
    { key: "Content-Security-Policy", value: `frame-ancestors ${frameAncestors}` },
  ];
}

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
          ...frameHeaders(),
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
