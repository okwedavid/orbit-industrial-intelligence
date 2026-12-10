"use client";

export const TOKEN_KEY = "orbit_token";
export const ORG_KEY = "orbit_org";

/**
 * Session storage that cannot throw.
 *
 * `localStorage` is not always available. A document rendered inside a
 * sandboxed iframe without `allow-same-origin` has a null origin, and merely
 * *reading* the property raises a SecurityError:
 *
 *   Failed to read the 'localStorage' property from 'Window':
 *     The document is sandboxed and lacks the 'allow-same-origin' flag.
 *
 * Hosted previews render the app exactly that way, so a bare
 * `localStorage.setItem(...)` runs *after* a successful login response and
 * throws, so the session is never established: the user types correct
 * credentials and silently stays on the page. This is cheaper to fix in the
 * storage layer than to explain in a support note.
 *
 * Falls back to an in-memory map, so within one document the session works end
 * to end and survives client-side navigation. It is lost on a full reload,
 * which is the honest cost of a browser that forbids storage.
 */
const memory = new Map<string, string>();
let storageWarned = false;

function store(): Storage | null {
  if (typeof window === "undefined") return null;
  try {
    // The property access itself throws inside a cross-origin sandboxed frame.
    const s = window.localStorage;
    const probe = "__orbit_probe__";
    s.setItem(probe, "1");
    s.removeItem(probe);
    return s;
  } catch {
    if (!storageWarned) {
      storageWarned = true;
      // eslint-disable-next-line no-console
      console.warn(
        "[orbit] localStorage unavailable (sandboxed frame or blocked cookies); " +
          "keeping this session in memory for the current page.",
      );
    }
    return null;
  }
}

function read(key: string): string | null {
  const s = store();
  if (s) {
    try {
      return s.getItem(key);
    } catch {
      /* fall through to memory */
    }
  }
  return memory.get(key) ?? null;
}

function write(key: string, value: string): void {
  const s = store();
  if (s) {
    try {
      s.setItem(key, value);
      return;
    } catch {
      /* quota or policy — fall through to memory */
    }
  }
  memory.set(key, value);
}

function drop(key: string): void {
  const s = store();
  if (s) {
    try {
      s.removeItem(key);
    } catch {
      /* ignore */
    }
  }
  memory.delete(key);
}

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return read(TOKEN_KEY);
}
export function setSession(token: string, orgId: string) {
  write(TOKEN_KEY, token);
  write(ORG_KEY, orgId);
}
export function clearSession() {
  drop(TOKEN_KEY);
  drop(ORG_KEY);
}
export function getOrg(): string | null {
  if (typeof window === "undefined") return null;
  return read(ORG_KEY);
}
/** Persist the active organisation without assuming storage is writable. */
export function setOrg(orgId: string): void {
  write(ORG_KEY, orgId);
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

const BASE = "/api/v1";

export async function api<T = any>(
  path: string,
  opts: RequestInit & { raw?: boolean } = {},
): Promise<T> {
  const token = getToken();
  const org = getOrg();
  const headers = new Headers(opts.headers || {});
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (org) headers.set("X-Organisation-Id", org);
  if (opts.body && !(opts.body instanceof FormData)) headers.set("Content-Type", "application/json");

  const res = await fetch(`${BASE}${path}`, {
    ...opts,
    headers,
    credentials: "include",
    cache: "no-store",
  });
  if (res.status === 401 && typeof window !== "undefined" && !path.startsWith("/auth/")) {
    // The stored token is stale, revoked or signed by a previous server key.
    // Drop it and go back to sign-in, carrying the reason so the user sees a
    // sentence instead of a bare error box on a screen they expected to work.
    clearSession();
    if (!window.location.pathname.startsWith("/login")) {
      window.location.href = "/login?reason=expired";
    }
  }
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? body);
    } catch {
      /* keep default */
    }
    throw new ApiError(detail, res.status);
  }
  if (opts.raw) return res as unknown as T;
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

/** Fetch a protected binary (image/file) and return a blob URL for <img src>. */
export async function apiBlobUrl(path: string): Promise<string> {
  const token = getToken();
  const org = getOrg();
  const res = await fetch(`${BASE}${path}`, {
    headers: {
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(org ? { "X-Organisation-Id": org } : {}),
    },
    credentials: "include",
  });
  if (!res.ok) throw new ApiError(`Asset fetch failed (${res.status})`, res.status);
  const blob = await res.blob();
  return URL.createObjectURL(blob);
}

export async function downloadFile(path: string, filename: string) {
  const token = getToken();
  const org = getOrg();
  const res = await fetch(`${BASE}${path}`, {
    headers: {
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(org ? { "X-Organisation-Id": org } : {}),
    },
    credentials: "include",
  });
  if (!res.ok) throw new ApiError(`Download failed (${res.status})`, res.status);
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export const fmt = {
  n(v: number | null | undefined, digits = 0) {
    if (v === null || v === undefined || Number.isNaN(v)) return "—";
    return v.toLocaleString(undefined, { maximumFractionDigits: digits, minimumFractionDigits: digits });
  },
  date(iso: string | null | undefined) {
    if (!iso) return "—";
    return new Date(iso).toLocaleDateString(undefined, { day: "2-digit", month: "short", year: "numeric" });
  },
  datetime(iso: string | null | undefined) {
    if (!iso) return "—";
    return new Date(iso).toLocaleString(undefined, { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
  },
  pct(v: number | null | undefined, digits = 0) {
    if (v === null || v === undefined) return "—";
    return `${(v * 100).toFixed(digits)}%`;
  },
};
