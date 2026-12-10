"use client";

import clsx from "clsx";
import {
  Activity,
  Bell,
  Boxes,
  Brain,
  Factory,
  FileBarChart2,
  Gauge,
  LayoutDashboard,
  LogOut,
  Menu,
  ScanEye,
  Settings,
  Wrench,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { Logo } from "./Logo";

const NAV = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/assets", label: "Assets", icon: Boxes },
  { href: "/vision", label: "Vision", icon: ScanEye },
  { href: "/predict", label: "Predict", icon: Activity },
  { href: "/anomalies", label: "Anomalies", icon: Gauge },
  { href: "/twin", label: "Digital Twin", icon: Factory },
  { href: "/maintenance", label: "Maintenance", icon: Wrench },
  { href: "/intelligence", label: "Intelligence", icon: Brain },
  { href: "/reports", label: "Reports", icon: FileBarChart2 },
  { href: "/admin", label: "Administration", icon: Settings },
];

export function Shell({ children }: { children: React.ReactNode }) {
  const { me, loading, activeOrg, logout } = useAuth();
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const [notifs, setNotifs] = useState<any[]>([]);
  const [notifOpen, setNotifOpen] = useState(false);

  useEffect(() => {
    if (!me) return;
    api<any[]>("/notifications").then(setNotifs).catch(() => {});
  }, [me, pathname]);

  useEffect(() => setOpen(false), [pathname]);

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-slate-orbit">
        <div className="flex flex-col items-center gap-3">
          <Logo size={34} />
          <span>Starting ORBIT…</span>
        </div>
      </div>
    );
  }

  if (!me) {
    if (typeof window !== "undefined" && !window.location.pathname.startsWith("/login") && !window.location.pathname.startsWith("/register")) {
      window.location.href = "/login";
    }
    // Returning null is not enough on its own: `children` is an element that
    // React creates while rendering the layout, so the page's own effects could
    // still run and fire API calls with no token before this redirect lands.
    // The result was a 401 ("Not authenticated") rendered on a screen the user
    // was about to be sent away from. Do not hand `children` to the tree until
    // a session exists.
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-slate-orbit">
        <div className="flex flex-col items-center gap-3">
          <Logo size={34} />
          <span>Signing you in…</span>
        </div>
      </div>
    );
  }

  const unread = notifs.filter((n) => !n.read).length;
  const isDemo = activeOrg?.is_demo;

  return (
    <div className="flex min-h-screen">
      {/* Sidebar */}
      <aside
        className={clsx(
          "fixed inset-y-0 left-0 z-40 flex w-60 flex-col border-r border-edge/70 bg-panel2/95 backdrop-blur transition-transform lg:static lg:translate-x-0",
          open ? "translate-x-0" : "-translate-x-full",
        )}
      >
        <div className="flex h-14 items-center justify-between border-b border-edge/60 px-4">
          <Link href="/" aria-label="ORBIT overview">
            <Logo />
          </Link>
          <button className="lg:hidden" onClick={() => setOpen(false)} aria-label="Close menu">
            <X size={18} />
          </button>
        </div>
        <nav className="flex-1 space-y-0.5 overflow-y-auto p-2" aria-label="Main navigation">
          {NAV.map((item) => {
            const active = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={clsx(
                  "flex items-center gap-2.5 rounded-md px-2.5 py-2 text-[13px] font-medium transition-colors",
                  active ? "bg-teal/10 text-teal-bright" : "text-slate-orbit hover:bg-white/[0.04] hover:text-warm",
                )}
                aria-current={active ? "page" : undefined}
              >
                <Icon size={16} />
                {item.label}
              </Link>
            );
          })}
        </nav>
        <div className="border-t border-edge/60 p-3">
          {isDemo && (
            <div className="mb-2 rounded border border-amber/30 bg-amber/5 px-2 py-1.5 text-[10px] leading-snug text-amber">
              Demonstration environment — all telemetry & documents are sample data.
            </div>
          )}
          <div className="flex items-center justify-between gap-2">
            <div className="min-w-0">
              <div className="truncate text-[12px] font-medium text-warm">{me.full_name}</div>
              <div className="truncate text-[10px] uppercase tracking-wider text-slate-orbit">{me.role.replace(/_/g, " ")}</div>
            </div>
            <button onClick={logout} className="btn !border-transparent !bg-transparent !p-1.5 text-slate-orbit hover:text-coral" title="Sign out" aria-label="Sign out">
              <LogOut size={15} />
            </button>
          </div>
        </div>
      </aside>

      {/* Main */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-edge/70 bg-graphite/90 px-4 backdrop-blur">
          <button className="lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu">
            <Menu size={20} />
          </button>
          <div className="min-w-0 flex-1">
            <span className="hidden text-[12px] text-slate-orbit sm:inline">{activeOrg?.name}</span>
          </div>
          <div className="relative">
            <button
              className="btn !border-transparent !bg-transparent relative !p-2 text-slate-orbit hover:text-warm"
              onClick={() => {
                setNotifOpen((v) => !v);
                if (!notifOpen) api("/notifications/read-all", { method: "POST" }).then(() => setNotifs((ns) => ns.map((n) => ({ ...n, read: true })))).catch(() => {});
              }}
              aria-label={`Notifications${unread ? ` (${unread} unread)` : ""}`}
              aria-expanded={notifOpen}
            >
              <Bell size={18} />
              {unread > 0 && (
                <span className="absolute right-1 top-1 flex h-3.5 min-w-3.5 items-center justify-center rounded-full bg-coral px-1 text-[9px] font-bold text-white">
                  {unread}
                </span>
              )}
            </button>
            {notifOpen && (
              <div className="absolute right-0 top-11 z-50 w-80 rounded-lg border border-edge bg-panel shadow-card">
                <div className="border-b border-edge/60 px-3 py-2 text-[12px] font-semibold">Notifications</div>
                <div className="max-h-80 overflow-y-auto">
                  {notifs.length === 0 && <div className="px-3 py-6 text-center text-xs text-slate-orbit">Nothing yet.</div>}
                  {notifs.map((n) => (
                    <div key={n.id} className="border-b border-edge/40 px-3 py-2.5 last:border-0">
                      <div className="text-[12px] font-medium text-warm">{n.title}</div>
                      {n.body && <div className="mt-0.5 text-[11px] text-slate-orbit">{n.body}</div>}
                      <div className="mt-1 text-[10px] text-slate-orbit/70">{new Date(n.at).toLocaleString()}</div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </header>
        <main className="grid-bg min-h-[calc(100vh-56px)] flex-1 p-4 md:p-6">{children}</main>
      </div>
    </div>
  );
}
