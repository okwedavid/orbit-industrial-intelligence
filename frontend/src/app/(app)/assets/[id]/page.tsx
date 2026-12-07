"use client";

import { ArrowLeft, Plus } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Line, LineChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis, ReferenceLine } from "recharts";
import { api, fmt } from "@/lib/api";
import { DemoBadge, ErrorBox, PageHeader, Section, Spinner, StatusBadge, StatusDot, Tabs } from "@/lib/ui";

const tooltipStyle = { background: "#1B2426", border: "1px solid #31403F", borderRadius: 6, fontSize: 12, color: "#F4F4EE" };

export default function AssetDetailPage() {
  const params = useParams<{ id: string }>();
  const id = params.id;
  const [asset, setAsset] = useState<any>(null);
  const [tab, setTab] = useState("overview");
  const [series, setSeries] = useState<any>(null);
  const [inspections, setInspections] = useState<any[]>([]);
  const [anomalies, setAnomalies] = useState<any[]>([]);
  const [tasks, setTasks] = useState<any[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [channel, setChannel] = useState<string>("");

  useEffect(() => {
    setErr(null);
    api(`/assets/${id}`).then(setAsset).catch((e) => setErr(e.message));
    api(`/inspections?asset_id=${id}&page_size=10`).then((r) => setInspections(r.items)).catch(() => {});
    api(`/anomalies?asset_id=${id}&status=&page_size=10`).then((r) => setAnomalies(r.items)).catch(() => {});
    api(`/tasks?asset_id=${id}&page_size=10`).then((r) => setTasks(r.items)).catch(() => {});
  }, [id]);

  useEffect(() => {
    if (tab === "telemetry") {
      api(`/telemetry/series?asset_id=${id}&hours=336`).then((r) => {
        setSeries(r);
        const chs = Object.keys(r.series);
        if (chs.length && !channel) setChannel(chs.includes("vibration") ? "vibration" : chs[0]);
      }).catch((e) => setErr(e.message));
    }
  }, [tab, id]);

  if (err) return <ErrorBox message={err} onRetry={() => window.location.reload()} />;
  if (!asset) return <Spinner label="Loading asset…" />;

  const readings: any[] = series?.series?.[channel] ?? [];
  const chartData = readings.map((r) => ({ t: r.ts, v: r.value }));
  const simulated = readings.some((r) => r.simulated);

  return (
    <div>
      <Link href="/assets" className="mb-3 inline-flex items-center gap-1 text-xs text-slate-orbit hover:text-warm"><ArrowLeft size={13} /> Asset registry</Link>
      <PageHeader
        title={asset.name}
        subtitle={
          <span className="flex flex-wrap items-center gap-2">
            <span className="num text-[12px]">{asset.asset_tag}</span>
            <span className="flex items-center gap-1.5"><StatusDot status={asset.status} /> {asset.status.replace(/_/g, " ")}</span>
            <span>· {asset.facility_name}{asset.line_name ? ` / ${asset.line_name}` : ""}</span>
            {asset.category && <span>· {asset.category}</span>}
            {asset.is_demo && <DemoBadge />}
          </span>
        }
        actions={
          <>
            {asset.open_anomalies > 0 && <Link href={`/anomalies?asset=${id}`} className="btn-danger">{asset.open_anomalies} open anomalies</Link>}
            <Link href={`/vision?asset=${id}`} className="btn-primary">Inspect this machine</Link>
          </>
        }
      />

      <div className="grid gap-3 md:grid-cols-4">
        <MiniStat label="Open tasks" value={asset.open_tasks} />
        <MiniStat label="Open anomalies" value={asset.open_anomalies} tone={asset.open_anomalies ? "coral" : undefined} />
        <MiniStat label="Maintenance interval" value={asset.maintenance_interval_days ? `${asset.maintenance_interval_days} d` : "—"} />
        <MiniStat label="Last maintained" value={fmt.date(asset.last_maintenance_on)} />
      </div>

      <div className="mt-5">
        <Tabs
          tabs={[
            { id: "overview", label: "Overview" },
            { id: "telemetry", label: "Sensor history", count: asset.sensors.length },
            { id: "inspections", label: "Inspections", count: inspections.length },
            { id: "anomalies", label: "Anomalies", count: anomalies.length },
            { id: "maintenance", label: "Maintenance", count: tasks.length },
          ]}
          active={tab}
          onChange={setTab}
        />
      </div>

      <div className="mt-4">
        {tab === "overview" && (
          <div className="grid gap-4 lg:grid-cols-2">
            <Section title="Specification">
              <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-[13px]">
                {[
                  ["Manufacturer", asset.manufacturer], ["Model", asset.model], ["Serial number", asset.serial_number],
                  ["Category", asset.category], ["Location", asset.location], ["Installed", fmt.date(asset.installed_on)],
                  ["Facility", asset.facility_name], ["Line", asset.line_name],
                ].map(([k, v]) => (
                  <div key={k as string}><dt className="text-[10px] uppercase tracking-wider text-slate-orbit">{k}</dt><dd className="text-warm">{v || "—"}</dd></div>
                ))}
              </dl>
              {asset.description && <p className="mt-3 border-t border-edge/40 pt-3 text-[12px] leading-relaxed text-slate-orbit">{asset.description}</p>}
            </Section>
            <Section title="Instrumentation" right={<Link href="/predict" className="text-[11px] link">Recording & analytics</Link>}>
              {asset.sensors.length === 0 ? (
                <p className="text-xs text-slate-orbit">No sensors configured. Add sensors in Predict → sensor configuration to collect telemetry.</p>
              ) : (
                <ul className="divide-y divide-edge/40">
                  {asset.sensors.map((s: any) => (
                    <li key={s.id} className="flex items-center justify-between py-2 text-[13px]">
                      <span className="text-warm">{s.name} {s.is_demo && <DemoBadge small />}</span>
                      <span className="num text-[11px] text-slate-orbit">{s.channel} · {s.unit}</span>
                    </li>
                  ))}
                </ul>
              )}
              {asset.latest_inspection && (
                <div className="mt-3 rounded border border-edge/50 p-2.5 text-[12px]">
                  Latest inspection: <StatusBadge status={asset.latest_inspection.decision} /> {asset.latest_inspection.top_label} · {fmt.datetime(asset.latest_inspection.created_at)}
                </div>
              )}
            </Section>
          </div>
        )}

        {tab === "telemetry" && (
          <Section
            title="Sensor history"
            right={
              <div className="flex items-center gap-2">
                {simulated && <span className="demo-chip">Simulated telemetry</span>}
                <select className="select !w-auto !py-1 !text-xs" value={channel} onChange={(e) => setChannel(e.target.value)} aria-label="Sensor channel">
                  {Object.keys(series?.series ?? {}).map((c) => <option key={c}>{c}</option>)}
                </select>
              </div>
            }
          >
            {!series ? (
              <Spinner label="Loading telemetry…" />
            ) : readings.length === 0 ? (
              <p className="text-xs text-slate-orbit">No readings for this channel in the last 14 days.</p>
            ) : (
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={chartData} margin={{ top: 6, right: 8, bottom: 0, left: -12 }}>
                    <CartesianGrid stroke="#31403F" strokeOpacity={0.35} vertical={false} />
                    <XAxis dataKey="t" tick={{ fontSize: 10, fill: "#718083" }} tickLine={false} axisLine={false} tickFormatter={(v) => new Date(v).toLocaleDateString(undefined, { month: "short", day: "numeric" })} minTickGap={40} />
                    <YAxis tick={{ fontSize: 10, fill: "#718083" }} tickLine={false} axisLine={false} domain={["auto", "auto"]} />
                    <Tooltip contentStyle={tooltipStyle} labelFormatter={(v) => new Date(v).toLocaleString()} formatter={(v: any) => [`${v}`, channel]} />
                    <Line type="monotone" dataKey="v" stroke="#19B7A5" dot={false} strokeWidth={1.5} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
            <p className="mt-2 text-[11px] text-slate-orbit">Values come from the readings table with full provenance (source, batch, simulation flag). {simulated && "This series is DEMONSTRATION data generated by the ORBIT simulator."}</p>
          </Section>
        )}

        {tab === "inspections" && (
          <Section title="Inspection history" right={<Link href={`/vision?asset=${id}`} className="btn !py-1 !text-xs"><Plus size={12} /> New inspection</Link>}>
            {inspections.length === 0 ? <p className="text-xs text-slate-orbit">No inspections recorded for this machine.</p> : (
              <ul className="divide-y divide-edge/40">
                {inspections.map((i) => (
                  <li key={i.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                    <div className="flex items-center gap-2 text-[13px]">
                      <StatusBadge status={i.decision} />
                      <Link href={`/vision/${i.id}`} className="text-warm hover:text-teal">{i.top_label ?? "—"}</Link>
                      <span className="num text-[11px] text-slate-orbit">score {i.top_score?.toFixed(3)}</span>
                      {i.severity && <StatusBadge status={i.severity} />}
                    </div>
                    <div className="flex items-center gap-3 text-[11px] text-slate-orbit">
                      <span>{i.status}</span>
                      <span>{fmt.datetime(i.created_at)}</span>
                      <Link className="link" href={`/vision/${i.id}`}>Open</Link>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Section>
        )}

        {tab === "anomalies" && (
          <Section title="Anomaly history">
            {anomalies.length === 0 ? <p className="text-xs text-slate-orbit">No anomalies recorded.</p> : (
              <ul className="divide-y divide-edge/40">
                {anomalies.map((a) => (
                  <li key={a.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-[13px]">
                    <div className="flex items-center gap-2">
                      <StatusBadge status={a.severity} />
                      <span className="text-warm">score {a.score?.toFixed(2)}</span>
                      <span className="text-slate-orbit">leading: {a.contributors?.[0]?.channel ?? "—"} (z={a.contributors?.[0]?.z ?? "—"})</span>
                      {a.is_simulated_data && <DemoBadge small />}
                    </div>
                    <div className="flex gap-3 text-[11px] text-slate-orbit"><span>{a.status}</span><span>{fmt.datetime(a.detected_at)}</span></div>
                  </li>
                ))}
              </ul>
            )}
          </Section>
        )}

        {tab === "maintenance" && (
          <Section title="Maintenance history" right={<Link href={`/maintenance?new=1&asset=${id}`} className="btn !py-1 !text-xs"><Plus size={12} /> Raise task</Link>}>
            {tasks.length === 0 ? <p className="text-xs text-slate-orbit">No maintenance tasks yet.</p> : (
              <ul className="divide-y divide-edge/40">
                {tasks.map((t) => (
                  <li key={t.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-[13px]">
                    <div className="flex items-center gap-2">
                      <StatusBadge status={t.status} /><Link href={`/maintenance/${t.id}`} className="text-warm hover:text-teal">{t.ref} · {t.title}</Link>
                    </div>
                    <div className="flex gap-3 text-[11px] text-slate-orbit"><span>{t.priority}</span><span>{fmt.date(t.created_at)}</span></div>
                  </li>
                ))}
              </ul>
            )}
          </Section>
        )}
      </div>
    </div>
  );
}

function MiniStat({ label, value, tone }: { label: string; value: any; tone?: string }) {
  return (
    <div className="card card-pad">
      <div className="label">{label}</div>
      <div className={`num mt-1 text-lg font-semibold ${tone === "coral" ? "text-coral" : "text-warm"}`}>{value}</div>
    </div>
  );
}
