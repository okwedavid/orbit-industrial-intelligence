"use client";

/**
 * Shared UI primitives for ORBIT. Every component is presentation-only and
 * reads the ORBIT palette from tailwind.config.ts (graphite / charcoal / teal /
 * lime / warm-white / amber / coral / slate). No purple, anywhere.
 */
import Link from "next/link";
import { AlertTriangle, X } from "lucide-react";
import type { ReactNode } from "react";

type Tone = "neutral" | "teal" | "amber" | "coral" | "lime" | "slate";

const TONE_TEXT: Record<Tone, string> = {
  neutral: "text-warm-white",
  teal: "text-teal",
  amber: "text-amber",
  coral: "text-coral",
  lime: "text-lime",
  slate: "text-slate-orbit",
};

/* ------------------------------------------------------------------ status */

const STATUS_TONE: Record<string, Tone> = {
  // asset / machine status
  operational: "teal",
  idle: "slate",
  under_review: "amber",
  maintenance: "amber",
  decommissioned: "slate",
  // severities
  low: "slate",
  medium: "amber",
  high: "coral",
  critical: "coral",
  // inspection decisions / findings
  pass: "teal",
  review: "amber",
  fail: "coral",
  // task statuses
  open: "amber",
  acknowledged: "amber",
  in_progress: "teal",
  awaiting_parts: "amber",
  resolved: "teal",
  closed: "slate",
  rejected: "coral",
  // misc
  indexed: "teal",
  processing: "amber",
  failed: "coral",
  online: "teal",
  offline: "slate",
  ok: "teal",
  warning: "amber",
  error: "coral",
};

const DOT_BG: Record<Tone, string> = {
  neutral: "bg-slate-orbit",
  teal: "bg-teal",
  amber: "bg-amber",
  coral: "bg-coral",
  lime: "bg-lime",
  slate: "bg-slate-orbit",
};

const BADGE_CLS: Record<Tone, string> = {
  neutral: "border-white/15 bg-white/5 text-warm-white/80",
  teal: "border-teal/30 bg-teal/10 text-teal",
  amber: "border-amber/30 bg-amber/10 text-amber",
  coral: "border-coral/30 bg-coral/10 text-coral",
  lime: "border-lime/30 bg-lime/10 text-lime",
  slate: "border-slate-orbit/30 bg-slate-orbit/10 text-slate-orbit",
};

export function StatusDot({ status }: { status?: string | null }) {
  const tone = STATUS_TONE[(status ?? "").toLowerCase()] ?? "neutral";
  const pulse = tone === "coral" ? "animate-pulse" : "";
  return <span aria-hidden className={`status-dot ${DOT_BG[tone]} ${pulse}`} title={status ?? undefined} />;
}

export function StatusBadge({ status, label }: { status?: string | null; label?: ReactNode }) {
  const key = (status ?? "").toLowerCase();
  const tone = STATUS_TONE[key] ?? "neutral";
  const text = label ?? (status ?? "—").replace(/_/g, " ");
  return (
    <span className={`badge capitalize ${BADGE_CLS[tone]}`}>
      <span className={`status-dot ${DOT_BG[tone]}`} />
      {text}
    </span>
  );
}

export function DemoBadge({ small = false }: { small?: boolean }) {
  return (
    <span className={`demo-chip ${small ? "text-[9px]" : ""}`} title="This record or organisation contains demonstration data, not customer data.">
      DEMO
    </span>
  );
}

/* ------------------------------------------------------------------ layout */

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div className="min-w-0">
        <h1 className="text-[22px] font-semibold tracking-tight text-warm-white">{title}</h1>
        {subtitle && <p className="mt-1 max-w-3xl text-[12.5px] leading-relaxed text-slate-orbit">{subtitle}</p>}
      </div>
      {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Section({
  title,
  hint,
  right,
  actions,
  children,
  className = "",
}: {
  title?: ReactNode;
  hint?: ReactNode;
  /** Header-right slot (kept as `right` to match call sites). */
  right?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  const aside = right ?? actions;
  return (
    <section className={`card card-pad ${className}`}>
      {(title || right || actions) && (
        <div className="mb-3 flex items-start justify-between gap-3">
          <div>
            {title && <h2 className="text-[13px] font-semibold uppercase tracking-wider text-warm-white/90">{title}</h2>}
            {hint && <p className="mt-1 text-[11.5px] leading-relaxed text-slate-orbit">{hint}</p>}
          </div>
          {aside && <div className="flex shrink-0 items-center gap-2">{aside}</div>}
        </div>
      )}
      {children}
    </section>
  );
}

export function Kpi({
  label,
  value,
  sub,
  tone = "neutral",
  icon,
  href,
}: {
  label: string;
  value: ReactNode;
  sub?: ReactNode;
  tone?: Tone;
  icon?: ReactNode;
  href?: string;
}) {
  const inner = (
    <div className="card card-pad h-full transition-colors hover:border-white/15">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[10.5px] font-medium uppercase tracking-wider text-slate-orbit">{label}</span>
        {icon && <span className="text-slate-orbit">{icon}</span>}
      </div>
      <div className={`num mt-2 text-[26px] font-semibold leading-none ${TONE_TEXT[tone]}`}>{value}</div>
      {sub && <div className="mt-1.5 text-[11px] text-slate-orbit">{sub}</div>}
    </div>
  );
  return href ? <Link href={href} className="block">{inner}</Link> : inner;
}

export function Tabs({
  tabs,
  active,
  onChange,
}: {
  tabs: { id: string; label: ReactNode; count?: ReactNode }[];
  active: string;
  onChange: (id: string) => void;
}) {
  return (
    <div role="tablist" className="flex flex-wrap items-center gap-1 border-b border-white/10">
      {tabs.map((t) => {
        const on = t.id === active;
        return (
          <button
            key={t.id}
            role="tab"
            aria-selected={on}
            onClick={() => onChange(t.id)}
            className={`-mb-px flex items-center gap-1.5 rounded-t-md border-b-2 px-3 py-2 text-[12px] transition-colors ${
              on
                ? "border-teal text-warm-white"
                : "border-transparent text-slate-orbit hover:text-warm-white/80"
            }`}
          >
            {t.label}
            {t.count !== undefined && t.count !== null && (
              <span className="num rounded bg-white/5 px-1.5 py-0.5 text-[10px] text-slate-orbit">{t.count}</span>
            )}
          </button>
        );
      })}
    </div>
  );
}

/* --------------------------------------------------------------- feedback */

export function Spinner({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-3 py-16 text-slate-orbit">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-teal/30 border-t-teal" />
      <span className="text-[12px]">{label}</span>
    </div>
  );
}

export function Empty({
  icon,
  title,
  hint,
  action,
}: {
  icon?: ReactNode;
  title: string;
  hint?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-white/10 bg-white/[0.015] px-6 py-14 text-center">
      {icon && <div className="mb-3 text-slate-orbit">{icon}</div>}
      <p className="text-[13.5px] font-medium text-warm-white/90">{title}</p>
      {hint && <p className="mt-1.5 max-w-md text-[12px] leading-relaxed text-slate-orbit">{hint}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="flex items-start gap-3 rounded-lg border border-coral/30 bg-coral/10 px-4 py-3">
      <AlertTriangle size={16} className="mt-0.5 shrink-0 text-coral" />
      <div className="min-w-0 flex-1">
        <p className="text-[12.5px] font-medium text-coral">Something went wrong</p>
        <p className="mt-0.5 break-words text-[12px] text-warm-white/70">{message}</p>
      </div>
      {onRetry && (
        <button onClick={onRetry} className="btn shrink-0 text-[11px]">
          Retry
        </button>
      )}
    </div>
  );
}

export function Toast({
  kind = "ok",
  message,
  onClose,
}: {
  kind?: "ok" | "err" | "info";
  message: ReactNode;
  onClose: () => void;
}) {
  const tone = kind === "err" ? "border-coral/40 bg-coral/15 text-coral" : kind === "info" ? "border-white/15 bg-white/10 text-warm-white" : "border-teal/40 bg-teal/15 text-teal";
  return (
    <div className={`fixed bottom-5 right-5 z-50 flex max-w-sm items-start gap-3 rounded-lg border px-4 py-3 shadow-xl backdrop-blur ${tone}`}>
      <p className="text-[12.5px] leading-snug">{message}</p>
      <button onClick={onClose} aria-label="Dismiss" className="shrink-0 opacity-70 hover:opacity-100">
        <X size={14} />
      </button>
    </div>
  );
}
