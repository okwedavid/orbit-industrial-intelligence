/**
 * Runtime reverse proxy for the ORBIT API.
 *
 * The browser only ever calls relative `/api/*` URLs. This handler forwards
 * those to the API at `API_INTERNAL_URL`, read on EVERY request — so the same
 * built image works locally, in Docker Compose and on Render without
 * rebuilding, and no internal hostname or API key ever reaches the client.
 *
 * Why not `rewrites()` in next.config.mjs? Rewrite destinations are resolved
 * at build time and frozen into the build manifest. Any platform that injects
 * the API host at deploy time would end up proxying to the build machine.
 */

import { NextRequest } from "next/server";

export const dynamic = "force-dynamic";
// Node runtime so we can stream request bodies and use fetch with duplex.
export const runtime = "nodejs";

const HOP_BY_HOP = new Set([
  "connection",
  "keep-alive",
  "proxy-authenticate",
  "proxy-authorization",
  "te",
  "trailer",
  "transfer-encoding",
  "upgrade",
  // `host` must be rewritten to the upstream host by fetch itself.
  "host",
  // Let the upstream set its own encoding/length.
  "content-length",
  "accept-encoding",
]);

function upstreamBase(): string {
  const raw = process.env.API_INTERNAL_URL || "http://127.0.0.1:8000";
  return raw.replace(/\/+$/, "");
}


/**
 * CORS for opaque origins.
 *
 * When this app is embedded in a sandboxed iframe without `allow-same-origin`,
 * the document origin is the literal string "null". The FastAPI CORS
 * middleware will not echo `Access-Control-Allow-Origin` for it (it only
 * echoes configured origins), so the browser rejects *every* fetch the page
 * makes — sign-in fails with "Failed to fetch" even though the API answered
 * 200. Normalising here, at the single browser-facing hop, keeps credentials
 * working in previews and embedded demos without loosening the API's own
 * allow-list.
 */
function applyCors(req: NextRequest, headers: Headers) {
  const origin = req.headers.get("origin");
  if (!origin) return;
  headers.set("access-control-allow-origin", origin);
  headers.set("access-control-allow-credentials", "true");
  headers.set("vary", "Origin");
}

/**
 * Preflight for the opaque-origin case. Browsers send OPTIONS before a
 * cross-origin JSON POST; answering it here avoids depending on the upstream
 * middleware's opinion of `Origin: null`.
 */
function preflight(req: NextRequest) {
  const headers = new Headers({
    "access-control-allow-methods": "GET, POST, PATCH, PUT, DELETE, OPTIONS",
    "access-control-allow-headers":
      req.headers.get("access-control-request-headers") ||
      "Authorization, Content-Type, X-Organisation-Id, X-Request-Id",
    "access-control-max-age": "600",
  });
  applyCors(req, headers);
  return new Response(null, { status: 204, headers });
}

async function proxy(req: NextRequest, ctx: { params: { path: string[] } }) {
  if (req.method === "OPTIONS") return preflight(req);

  const base = upstreamBase();
  const search = req.nextUrl.search || "";
  const target = `${base}/api/${ctx.params.path.join("/")}${search}`;

  const headers = new Headers();
  req.headers.forEach((value, key) => {
    if (!HOP_BY_HOP.has(key.toLowerCase())) headers.set(key, value);
  });
  // Preserve the original client IP for the API's audit log when available.
  const forwardedFor = req.headers.get("x-forwarded-for");
  if (forwardedFor) headers.set("x-forwarded-for", forwardedFor);

  const hasBody = !["GET", "HEAD"].includes(req.method);

  let upstream: Response;
  try {
    upstream = await fetch(target, {
      method: req.method,
      headers,
      body: hasBody ? req.body : undefined,
      // Required by Node's fetch when streaming a request body.
      ...(hasBody ? { duplex: "half" } : {}),
      redirect: "manual",
      cache: "no-store",
    } as RequestInit);
  } catch {
    // Never leak the internal host in the error surfaced to the browser.
    return new Response(
      JSON.stringify({
        detail: "The API is unreachable from the web server. Check API_INTERNAL_URL and that the API service is running.",
      }),
      {
        status: 502,
        headers: (() => {
          const h = new Headers({ "content-type": "application/json" });
          applyCors(req, h);
          return h;
        })(),
      },
    );
  }

  const responseHeaders = new Headers();
  upstream.headers.forEach((value, key) => {
    if (!HOP_BY_HOP.has(key.toLowerCase())) responseHeaders.set(key, value);
  });
  applyCors(req, responseHeaders);
  // Re-set cookies so `Path=/api` and HttpOnly survive the proxy hop.
  const setCookie = upstream.headers.getSetCookie?.() ?? [];
  for (const cookie of setCookie) responseHeaders.append("set-cookie", cookie);

  return new Response(upstream.body, {
    status: upstream.status,
    statusText: upstream.statusText,
    headers: responseHeaders,
  });
}

export { proxy as GET, proxy as POST, proxy as PUT, proxy as PATCH, proxy as DELETE, proxy as HEAD, proxy as OPTIONS };
