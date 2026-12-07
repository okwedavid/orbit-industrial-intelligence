"use client";

import { Activity, AlertTriangle, Boxes, ClipboardCheck, Factory, Wrench } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, fmt } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { DemoBadge, Empty, ErrorBox, Kpi, PageHeader, Section, Spinner, StatusBadge, StatusDot } from "@/lib/ui";

const tooltipStyle = {
  background: "#1B2426",
  border: "1px solid #31403F",
  borderRadius: 6,
  fontSize: 12,
  color: "#F4F4EE",
};

export default function OverviewPage() {
  const { activeOrg } = useAuth();
  const [data, setData] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [days, setDays] = useState(14);

  const load = () => {
    setErr(null);
    api(`/overview?days=${days}`).then(setData).catch((e) => setErr(e.message));
  };
  useEffect(load, [days]);

  if (err) return <ErrorBox message={err} onRetry={load} />;
  if (!data) return <Spinner label="Loading plant overview…" />;

  const k = data.kpis;
  const isDemo = data.meta.demo_mode;
  const statusData = Object.entries(k.status_counts as Record<string, number>)
    .filter(([, v]) => v > 0)
    .map(([name, value]) => ({ name, value }));
  const severityData = Object.entries(data.anomaly_severity as Record<string, number>).map(([name, value]) => ({ name, value }));
  const SEV_COLORS: Record<string, string> = { low: "#718083", medium: "#E5A93D", high: "#E46D56", critical: "#B8523F" };
  const STATUS_LABELS: Record<string, string> = { operational: "#19B7A5", idle: "#718083", under_review: "#E5A93D", maintenance: "#E46D56", decommissioned: "#31403F" };

  const hasData = k.machines > 0;

  return (
    <div>
      <PageHeader
        title="Plant overview"
        subtitle={
          <>
            Live operational snapshot for <span className="text-warm">{activeOrg?.name}</span>. Every figure below is computed from records in this workspace.
            {isDemo && <span className="ml-2"><DemoBadge /> <span className="text-amber">Demonstration data</span></span>}
          </>
        }
        actions={
          <>
            <select className="select !w-auto" value={days} onChange={(e) => setDays(Number(e.target.value))} aria-label="Time range">
              {[7, 14, 30, 90].map((d) => (
                <option key={d} value={d}>Last {d} days</option>
              ))}
            </select>
            <Link href="/vision" className="btn-primary">New inspection</Link>
          </>
        }
      />

      {!hasData ? (
        <Empty
          title="No machines registered yet"
          hint="Register a facility and your first machine to start collecting inspections, telemetry and maintenance history."
          action={<Link href="/assets" className="btn-primary">Go to asset registry</Link>}
          icon={<Boxes size={22} />}
        />
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-7">
            <Kpi label="Facilities" value={k.facilities} icon={<Factory size={14} />} href="/assets" />
            <Kpi label="Production lines" value={k.production_lines} />
            <Kpi label="Machines" value={k.machines} sub={`${k.status_counts.operational} operational`} icon={<Boxes size={14} />} href="/assets" />
            <Kpi label="Open findings" value={k.open_findings} tone={k.open_findings ? "amber" : "neutral"} sub={`${k.critical_findings} critical · ${k.high_findings} high`} icon={<ClipboardCheck size={14} />} href="/vision" />
            <Kpi label="Active anomalies" value={k.active_anomalies} tone={k.active_anomalies ? "coral" : "neutral"} icon={<Activity size={14} />} href="/anomalies" />
            <Kpi label="Open tasks" value={k.open_tasks} tone={k.overdue_tasks ? "amber" : "neutral"} sub={`${k.overdue_tasks} overdue`} icon={<Wrench size={14} />} href="/maintenance" />
            <Kpi label="Ingestion" value={data.ingestion.last_reading_at ? "Active" : "None"} sub={data.ingestion.last_reading_at ? `last reading ${fmt.datetime(data.ingestion.last_reading_at)}` : "no telemetry yet"} tone={data.ingestion.last_reading_at ? "teal" : "neutral"} icon={<Activity size={14} />} href="/predict" />
          </div>

          <div className="mt-4 grid gap-4 xl:grid-cols-3">
            <Section title={`Inspection activity — last ${days} days`} className="xl:col-span-2" right={<span className="text-[11px] text-slate-orbit">decisions per day</span>}>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={data.inspection_trend} margin={{ top: 4, right: 8, bottom: 0, left: -20 }}>
                    <defs>
                      <linearGradient id="gp" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#19B7A5" stopOpacity={0.35} /><stop offset="100%" stopColor="#19B7A5" stopOpacity={0} /></linearGradient>
                      <linearGradient id="gr" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#E5A93D" stopOpacity={0.3} /><stop offset="100%" stopColor="#E5A93D" stopOpacity={0} /></linearGradient>
                      <linearGradient id="gf" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#E46D56" stopOpacity={0.35} /><stop offset="100%" stopColor="#E46D56" stopOpacity={0} /></linearGradient>
                    </defs>
                    <CartesianGrid stroke="#31403F" strokeOpacity={0.35} vertical={false} />
                    <XAxis dataKey="date" tick={{ fontSize: 10, fill: "#718083" }} tickLine={false} axisLine={false} tickFormatter={(v) => v.slice(5)} />
                    <YAxis tick={{ fontSize: 10, fill: "#718083" }} tickLine={false} axisLine={false} allowDecimals={false} />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Area type="monotone" dataKey="pass" stroke="#19B7A5" fill="url(#gp)" strokeWidth={1.6} />
                    <Area type="monotone" dataKey="review" stroke="#E5A93D" fill="url(#gr)" strokeWidth={1.4} />
                    <Area type="monotone" dataKey="fail" stroke="#E46D56" fill="url(#gf)" strokeWidth={1.6} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
              <div className="mt-1 flex gap-4 text-[11px] text-slate-orbit">
                <span className="flex items-center gap-1.5"><i className="status-dot bg-teal" /> Pass</span>
                <span className="flex items-center gap-1.5"><i className="status-dot bg-amber" /> Review</span>
                <span className="flex items-center gap-1.5"><i className="status-dot bg-coral" /> Fail</span>
              </div>
            </Section>

            <div className="grid gap-4">
              <Section title="Machine status">
                {statusData.length === 0 ? (
                  <div className="text-xs text-slate-orbit">No machines.</div>
                ) : (
                  <div className="flex items-center gap-4">
                    <div className="h-28 w-28 shrink-0">
                      <ResponsiveContainer width="100%" height="100%">
                        <PieChart>
                          <Pie data={statusData} dataKey="value" innerRadius={32} outerRadius={52} paddingAngle={2} stroke="none">
                            {statusData.map((s) => (
                              <Cell key={s.name} fill={STATUS_LABELS[s.name] ?? "#718083"} />
                            ))}
                          </Pie>
                          <Tooltip contentStyle={tooltipStyle} />
                        </PieChart>
                      </ResponsiveContainer>
                    </div>
                    <div className="min-w-0 flex-1 space-y-1.5">
                      {Object.entries(k.status_counts).map(([s, v]) => (
                        <div key={s} className="flex items-center justify-between text-[12px]">
                          <span className="flex items-center gap-1.5 capitalize text-slate-orbit"><StatusDot status={s} /> {s.replace(/_/g, " ")}</span>
                          <span className="num text-warm">{v as number}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </Section>
              <Section title="Open anomalies by severity">
                <div className="space-y-2">
                  {severityData.map((s) => {
                    const total = severityData.reduce((a, b) => a + b.value, 0) || 1;
                    return (
                      <div key={s.name}>
                        <div className="mb-1 flex justify-between text-[11px] capitalize text-slate-orbit">
                          <span>{s.name}</span>
                          <span className="num">{s.value}</span>
                        </div>
                        <div className="h-1.5 overflow-hidden rounded bg-white/5">
                          <div className="h-full rounded" style={{ width: `${(s.value / total) * 100}%`, background: SEV_COLORS[s.name] }} />
                        </div>
                      </div>
                    );
                  })}
                </div>
              </Section>
            </div>
          </div>

          <div className="mt-4 grid gap-4 xl:grid-cols-3">
            <Section title="Recent machine events" className="xl:col-span-2" right={<span className="text-[11px] text-slate-orbit">anomalies · inspections · tasks</span>}>
              {data.recent_events.length === 0 ? (
                <div className="text-xs text-slate-orbit">No events in this period.</div>
              ) : (
                <ul className="divide-y divide-edge/40">
                  {data.recent_events.map((e: any, i: number) => (
                    <li key={i} className="flex items-center gap-3 py-2 first:pt-0 last:pb-0">
                      <EventIcon type={e.type} />
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-[12.5px] text-warm">
                          {e.type === "anomaly" && <><StatusBadge status={e.severity} /> <span className="ml-1">Anomaly on {e.asset_name}</span></>}
                          {e.type === "inspection" && <><StatusBadge status={e.decision} /> <span className="ml-1">Inspection {e.decision} on {e.asset_name}{e.label ? ` — ${e.label}` : ""}</span></>}
                          {e.type === "task" && <><StatusBadge status={e.status} /> <span className="ml-1">{e.ref}: {e.title}</span></>}
                        </div>
                      </div>
                      <span className="shrink-0 text-[11px] text-slate-orbit">{fmt.datetime(e.at)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </Section>

            <Section title="Facilities">
              <div className="space-y-2">
                {data.facilities.map((f: any) => (
                  <div key={f.facility_id} className="rounded-md border border-edge/50 p-2.5">
                    <div className="flex items-center justify-between">
                      <div className="text-[12.5px] font-medium text-warm">{f.name} {f.is_demo && <DemoBadge small />}</div>
                      <span className="num text-[11px] text-slate-orbit">{f.code}</span>
                    </div>
                    <div className="mt-1 flex gap-3 text-[11px] text-slate-orbit">
                      <span>{f.machines} machines</span>
                      <span className="text-teal">{f.operational} operational</span>
                      {f.attention > 0 && <span className="text-coral">{f.attention} need attention</span>}
                    </div>
                  </div>
                ))}
                {data.facilities.length === 0 && <div className="text-xs text-slate-orbit">No facilities yet.</div>}
              </div>
            </Section>
          </div>

          <p className="mt-6 flex items-center gap-1.5 text-[11px] text-slate-orbit/80">
            <AlertTriangle size={12} />
            Anomaly scores measure deviation from each machine&apos;s fitted baseline. They are not failure probabilities. ORBIT never controls equipment.
          </p>
        </>
      )}
    </div>
  );
}

function EventIcon({ type }: { type: string }) {
  const Icon = type === "anomaly" ? Activity : type === "inspection" ? ClipboardCheck : Wrench;
  return <Icon size={14} className="shrink-0 text-slate-orbit" />;
}
