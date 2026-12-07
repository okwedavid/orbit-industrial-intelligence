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

async function proxy(req: NextRequest, ctx: { params: { path: string[] } }) {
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
      { status: 502, headers: { "content-type": "application/json" } },
    );
  }

  const responseHeaders = new Headers();
  upstream.headers.forEach((value, key) => {
    if (!HOP_BY_HOP.has(key.toLowerCase())) responseHeaders.set(key, value);
  });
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
