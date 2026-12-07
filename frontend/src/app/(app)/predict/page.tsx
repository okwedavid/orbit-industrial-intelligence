"use client";

import { Activity, Database, FlaskConical, Plus, Upload } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, apiBlobUrl, fmt } from "@/lib/api";
import { DemoBadge, Empty, ErrorBox, PageHeader, Section, Spinner, StatusBadge, Tabs, Toast } from "@/lib/ui";

const tooltipStyle = { background: "#1B2426", border: "1px solid #31403F", borderRadius: 6, fontSize: 12, color: "#F4F4EE" };

export default function PredictPage() {
  const [assets, setAssets] = useState<any[]>([]);
  const [assetId, setAssetId] = useState("");
  const [series, setSeries] = useState<any>(null);
  const [batches, setBatches] = useState<any>(null);
  const [models, setModels] = useState<any[]>([]);
  const [tab, setTab] = useState("analytics");
  const [channels, setChannels] = useState<string[]>([]);
  const [toast, setToast] = useState<{ kind: "ok" | "err"; msg: string } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [scanning, setScanning] = useState(false);
  const [showSensor, setShowSensor] = useState(false);
  const [sensor, setSensor] = useState({ name: "", channel: "vibration", unit: "mm/s", min_value: "", max_value: "" });
  const [hours, setHours] = useState(336);
  const fileRef = useRef<HTMLInputElement>(null);

  const loadBatches = () => api<any>("/telemetry/batches?page_size=20").then(setBatches).catch((e) => setErr(e.message));

  useEffect(() => {
    api<any>("/assets?page_size=200").then((r) => {
      setAssets(r.items);
      if (r.items.length) setAssetId(r.items[0].id);
    }).catch((e) => setErr(e.message));
    api<any>("/models").then((r) => setModels(r)).catch(() => {});
    loadBatches();
  }, []);

  useEffect(() => {
    if (!assetId) return;
    setSeries(null);
    api(`/telemetry/series?asset_id=${assetId}&hours=${hours}`).then((r) => {
      setSeries(r);
      const chs = Object.keys(r.series);
      setChannels(chs.length ? chs : []);
    }).catch((e) => setErr(e.message));
  }, [assetId, hours]);

  const scan = async () => {
    setScanning(true);
    try {
      const r = await api<any>(`/telemetry/anomalies/scan?asset_id=${assetId}&hours=336`, { method: "POST" });
      setToast({ kind: "ok", msg: `${r.count} anomaly event(s) recorded for this asset` });
    } catch (e: any) {
      setToast({ kind: "err", msg: e.message });
    } finally {
      setScanning(false);
    }
  };

  const upload = async (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    try {
      const r = await api<any>("/telemetry/import/csv", { method: "POST", body: fd });
      setToast({ kind: r.status === "completed" ? "ok" : "err", msg: `Batch ${r.status}: ${r.rows_accepted}/${r.rows_total} rows accepted, ${r.rows_rejected} rejected, ${r.quality_report?.duplicate_readings_skipped ?? 0} duplicates skipped` });
      loadBatches();
    } catch (e: any) {
      setToast({ kind: "err", msg: e.message });
    }
  };

  const createSensor = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api("/sensors", { method: "POST", body: JSON.stringify({ ...sensor, asset_id: assetId, min_value: sensor.min_value ? Number(sensor.min_value) : null, max_value: sensor.max_value ? Number(sensor.max_value) : null }) });
      setShowSensor(false);
      setToast({ kind: "ok", msg: "Sensor configured" });
    } catch (e: any) {
      setToast({ kind: "err", msg: e.message });
    }
  };

  const model = models.find((m) => m.task === "anomaly_detection");

  return (
    <div>
      <PageHeader
        title="Predict — equipment health"
        subtitle="Telemetry ingestion with data-quality reporting, per-asset baselines and anomaly detection. Anomaly scores measure deviation from a machine's baseline — they are not failure probabilities."
        actions={
          <>
            <button className="btn" onClick={() => fileRef.current?.click()}><Upload size={14} /> Import telemetry CSV</button>
            <input ref={fileRef} type="file" accept=".csv" className="hidden" onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} />
            <button className="btn-primary" disabled={scanning || !assetId} onClick={scan}><Activity size={14} /> {scanning ? "Scanning…" : "Run anomaly scan"}</button>
          </>
        }
      />

      <div className="mb-4 flex flex-wrap items-center gap-2">
        <select className="select !w-auto" value={assetId} onChange={(e) => setAssetId(e.target.value)} aria-label="Select machine">
          {assets.map((a) => <option key={a.id} value={a.id}>{a.name} · {a.asset_tag}</option>)}
        </select>
        <select className="select !w-auto" value={hours} onChange={(e) => setHours(Number(e.target.value))} aria-label="Window">
          {[168, 336, 720, 2160].map((h) => <option key={h} value={h}>Last {h / 24} days</option>)}
        </select>
        <button className="btn !py-1.5 !text-xs" onClick={() => setShowSensor((v) => !v)}><Plus size={13} /> Configure sensor</button>
      </div>

      {showSensor && (
        <form onSubmit={createSensor} className="card card-pad mb-4 grid gap-3 md:grid-cols-5">
          <label><span className="label mb-1 block">Name</span><input className="input" required value={sensor.name} onChange={(e) => setSensor({ ...sensor, name: e.target.value })} /></label>
          <label><span className="label mb-1 block">Channel</span>
            <select className="select" value={sensor.channel} onChange={(e) => setSensor({ ...sensor, channel: e.target.value })}>
              {["vibration", "temperature", "pressure", "current", "speed", "runtime", "state", "other"].map((c) => <option key={c}>{c}</option>)}
            </select>
          </label>
          <label><span className="label mb-1 block">Unit</span><input className="input" required value={sensor.unit} onChange={(e) => setSensor({ ...sensor, unit: e.target.value })} /></label>
          <label><span className="label mb-1 block">Min / max</span><div className="flex gap-1"><input className="input" placeholder="min" value={sensor.min_value} onChange={(e) => setSensor({ ...sensor, min_value: e.target.value })} /><input className="input" placeholder="max" value={sensor.max_value} onChange={(e) => setSensor({ ...sensor, max_value: e.target.value })} /></div></label>
          <div className="flex items-end gap-2"><button className="btn-primary">Add</button></div>
        </form>
      )}

      {err && <ErrorBox message={err} />}

      <Tabs
        tabs={[{ id: "analytics", label: "Sensor analytics" }, { id: "batches", label: "Ingestion & data quality", count: batches?.total }]}
        active={tab}
        onChange={setTab}
      />

      <div className="mt-4">
        {tab === "analytics" && (
          series === null ? <Spinner label="Loading telemetry…" /> : channels.length === 0 ? (
            <Empty icon={<Database size={22} />} title="No telemetry for this machine" hint="Import a wide-format CSV with columns asset_tag, ts and one column per sensor channel (e.g. vibration, temperature), or generate demonstration data with `make seed --force`." />
          ) : (
            <div className="grid gap-4 lg:grid-cols-2">
              {channels.map((ch) => {
                const readings = series.series[ch];
                const simulated = readings.some((r: any) => r.simulated);
                const data = readings.map((r: any) => ({ t: r.ts, v: r.value }));
                const vals = readings.map((r: any) => r.value);
                const mean = vals.reduce((a: number, b: number) => a + b, 0) / (vals.length || 1);
                return (
                  <Section
                    key={ch}
                    title={ch}
                    right={<div className="flex items-center gap-2">{simulated && <span className="demo-chip">Simulated</span>}<span className="num text-[11px] text-slate-orbit">{readings[0]?.unit} · mean {mean.toFixed(2)}</span></div>}
                  >
                    <div className="h-44">
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={data} margin={{ top: 4, right: 6, bottom: 0, left: -18 }}>
                          <CartesianGrid stroke="#31403F" strokeOpacity={0.35} vertical={false} />
                          <XAxis dataKey="t" tick={{ fontSize: 9, fill: "#718083" }} tickLine={false} axisLine={false} tickFormatter={(v) => new Date(v).toLocaleDateString(undefined, { month: "short", day: "numeric" })} minTickGap={50} />
                          <YAxis tick={{ fontSize: 9, fill: "#718083" }} tickLine={false} axisLine={false} domain={["auto", "auto"]} />
                          <Tooltip contentStyle={tooltipStyle} labelFormatter={(v) => new Date(v).toLocaleString()} />
                          <Line type="monotone" dataKey="v" stroke="#19B7A5" dot={false} strokeWidth={1.4} />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  </Section>
                );
              })}
            </div>
          )
        )}

        {tab === "batches" && (
          <div className="space-y-4">
            {batches === null ? <Spinner /> : (
              <div className="card overflow-hidden">
                <table className="w-full">
                  <thead className="border-b border-edge/60 bg-panel2/60"><tr>
                    <th className="th">Batch</th><th className="th">Source</th><th className="th">Status</th>
                    <th className="th">Rows (acc / rej)</th><th className="th hidden md:table-cell">Duplicates skipped</th><th className="th">Created</th>
                  </tr></thead>
                  <tbody className="divide-y divide-edge/40">
                    {batches.items.map((b: any) => (
                      <tr key={b.id} className="row-hover">
                        <td className="td">{b.filename ?? b.kind} {b.is_simulated && <DemoBadge small />}</td>
                        <td className="td text-slate-orbit">{b.kind}</td>
                        <td className="td"><StatusBadge status={b.status === "completed" ? "operational" : b.status === "partial" ? "review" : "fail"} label={b.status} /></td>
                        <td className="td num text-[12px]">{b.rows_accepted} / {b.rows_rejected}</td>
                        <td className="td num hidden md:table-cell text-[12px]">{b.quality_report?.duplicate_readings_skipped ?? 0}</td>
                        <td className="td text-slate-orbit">{fmt.datetime(b.created_at)}</td>
                      </tr>
                    ))}
                    {batches.items.length === 0 && <tr><td className="td text-slate-orbit" colSpan={6}>No batches yet.</td></tr>}
                  </tbody>
                </table>
              </div>
            )}
            <div className="card card-pad">
              <div className="label mb-1 flex items-center gap-1.5"><FlaskConical size={12} /> Anomaly model provenance</div>
              {model ? (
                <div className="grid gap-2 text-[12px] md:grid-cols-2">
                  <div className="flex justify-between"><span className="text-slate-orbit">Model</span><span className="num">{model.key}@{model.version}</span></div>
                  <div className="flex justify-between"><span className="text-slate-orbit">Method</span><span className="text-right">{model.framework}</span></div>
                  <div className="flex justify-between"><span className="text-slate-orbit">Dataset</span><span className="text-right">{model.provenance?.datasets?.primary ?? "—"}</span></div>
                  <div className="flex justify-between"><span className="text-slate-orbit">C-MAPSS AUROC</span><span className="num">{model.metrics?.cmapss?.auroc ?? "—"}</span></div>
                  <div className="flex justify-between"><span className="text-slate-orbit">AI4I AUROC</span><span className="num">{model.metrics?.ai4i?.auroc ?? "—"}</span></div>
                  <div className="flex justify-between"><span className="text-slate-orbit">Semantics</span><span className="text-right text-amber">anomaly score ≠ failure probability</span></div>
                </div>
              ) : <p className="text-xs text-slate-orbit">Model not registered. Run <code className="num">make evaluate</code>.</p>}
            </div>
          </div>
        )}
      </div>
      {toast && <Toast kind={toast.kind} message={toast.msg} onClose={() => setToast(null)} />}
    </div>
  );
}
