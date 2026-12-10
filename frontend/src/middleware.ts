/**
 * CORS for opaque origins.
 *
 * A document rendered in a sandboxed iframe without `allow-same-origin` has
 * the literal origin "null". To that document *every* request is cross-origin —
 * including requests back to the Next.js server it came from. So:
 *
 *   • Next.js client-side navigation fetches `?_rsc=` payloads, which the
 *     browser rejects without `Access-Control-Allow-Origin`, and Next falls
 *     back to a full page load instead of a client transition.
 *   • A full page load destroys any in-memory state, which is exactly where
 *     the session lives when storage is unavailable (see `lib/api.ts`).
 *
 * The result was a sign-in that authenticated correctly and then silently
 * landed back on the sign-in page.
 *
 * Echoing the caller's own origin keeps ordinary same-origin navigation
 * untouched and does not weaken the API's allow-list: that lives on FastAPI and
 * is unaffected by this middleware. `/api/*` is handled by the rewrite-free
 * route handler, which applies its own CORS headers.
 */

import { NextRequest, NextResponse } from "next/server";

export function middleware(req: NextRequest) {
  const origin = req.headers.get("origin");

  // Ordinary same-origin requests send no Origin header (or send our own).
  // Only opaque origins need this treatment.
  if (!origin || origin === "null") {
    if (origin === "null") {
      // Preflight, or a real request from a sandboxed frame.
      if (req.method === "OPTIONS") {
        const headers = new Headers({
          "access-control-allow-origin": "null",
          "access-control-allow-credentials": "true",
          "access-control-allow-methods": "GET, POST, PATCH, PUT, DELETE, OPTIONS",
          "access-control-allow-headers":
            req.headers.get("access-control-request-headers") ||
            "Authorization, Content-Type, X-Organisation-Id, X-Request-Id",
          "access-control-max-age": "600",
          vary: "Origin",
        });
        return new NextResponse(null, { status: 204, headers });
      }

      const res = NextResponse.next();
      res.headers.set("access-control-allow-origin", "null");
      res.headers.set("access-control-allow-credentials", "true");
      res.headers.set("vary", "Origin");
      return res;
    }
    return NextResponse.next();
  }

  return NextResponse.next();
}

// Everything except static assets and the API proxy (which sets its own).
export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|api/).*)"],
};
