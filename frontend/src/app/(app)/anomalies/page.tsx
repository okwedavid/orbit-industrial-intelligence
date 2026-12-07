"use client";

import { Activity, ExternalLink } from "lucide-react";
import Link from "next/link";
import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { api, fmt } from "@/lib/api";
import { DemoBadge, Empty, ErrorBox, PageHeader, Spinner, StatusBadge, Toast } from "@/lib/ui";

export default function AnomaliesPage() {
  return (
    <Suspense fallback={<Spinner />}>
      <AnomalyCentre />
    </Suspense>
  );
}

function AnomalyCentre() {
  const search = useSearchParams();
  const [data, setData] = useState<any>(null);
  const [status, setStatus] = useState(search.get("status") ?? "open");
  const [severity, setSeverity] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [toast, setToast] = useState<{ kind: "ok" | "err"; msg: string } | null>(null);

  const load = () => {
    setErr(null);
    const p = new URLSearchParams({ page_size: "50" });
    if (status) p.set("status", status);
    if (severity) p.set("severity", severity);
    const asset = search.get("asset");
    if (asset) p.set("asset_id", asset);
    api(`/anomalies?${p}`).then(setData).catch((e) => setErr(e.message));
  };
  useEffect(load, [status, severity, search]);

  const setAnomalyStatus = async (id: string, s: string) => {
    try {
      await api(`/anomalies/${id}?status=${s}`, { method: "PATCH" });
      setToast({ kind: "ok", msg: `Anomaly ${s}` });
      load();
    } catch (e: any) {
      setToast({ kind: "err", msg: e.message });
    }
  };

  const raiseTask = async (a: any) => {
    try {
      const r = await api<any>("/tasks", {
        method: "POST",
        body: JSON.stringify({
          asset_id: a.asset_id,
          anomaly_id: a.id,
          title: `Investigate ${a.severity} ${a.contributors?.[0]?.channel ?? "signal"} deviation on ${a.asset_name}`,
          description: `Auto-drafted from anomaly ${a.id} (score ${a.score}). Confirm with a manual reading before corrective work.`,
          priority: a.severity === "critical" ? "critical" : a.severity === "high" ? "high" : "medium",
        }),
      });
      setToast({ kind: "ok", msg: `Task ${r.ref} created — anomaly acknowledged` });
      load();
    } catch (e: any) {
      setToast({ kind: "err", msg: e.message });
    }
  };

  return (
    <div>
      <PageHeader
        title="Anomaly centre"
        subtitle="Every anomaly stores the observed value, the expected baseline range, contributing signals, model version and its limitations. Review before acting — the score is a deviation measure, not a failure prediction."
      />

      <div className="mb-3 flex flex-wrap gap-2">
        <select className="select !w-auto" value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filter status">
          <option value="">All statuses</option>
          {["open", "acknowledged", "resolved", "dismissed"].map((s) => <option key={s}>{s}</option>)}
        </select>
        <select className="select !w-auto" value={severity} onChange={(e) => setSeverity(e.target.value)} aria-label="Filter severity">
          <option value="">All severities</option>
          {["critical", "high", "medium", "low"].map((s) => <option key={s}>{s}</option>)}
        </select>
      </div>

      {err && <ErrorBox message={err} onRetry={load} />}
      {!data && !err && <Spinner />}
      {data && data.items.length === 0 && (
        <Empty icon={<Activity size={22} />} title="No anomalies match these filters" hint="Run an anomaly scan from Predict, or adjust the filters. Anomalies appear only when a machine's behaviour departs from its fitted baseline." />
      )}
      {data && data.items.length > 0 && (
        <div className="space-y-2">
          {data.items.map((a: any) => (
            <div key={a.id} className="card">
              <button className="flex w-full flex-wrap items-center gap-3 px-4 py-3 text-left" onClick={() => setExpanded(expanded === a.id ? null : a.id)} aria-expanded={expanded === a.id}>
                <StatusBadge status={a.severity} />
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2 text-[13px]">
                    <span className="font-medium text-warm">{a.asset_name}</span>
                    <span className="num text-[11px] text-slate-orbit">{a.asset_tag}</span>
                    {a.is_simulated_data && <DemoBadge small />}
                    <span className="text-slate-orbit">— leading signal:</span>
                    <span className="text-amber">{a.contributors?.[0]?.channel ?? "—"}</span>
                    <span className="num text-[11px] text-slate-orbit">z={a.contributors?.[0]?.z?.toFixed?.(2) ?? "—"}</span>
                  </div>
                </div>
                <div className="flex items-center gap-3 text-[11px] text-slate-orbit">
                  <span className="num">score {a.score?.toFixed(2)}</span>
                  <StatusBadge status={a.status} />
                  <span>{fmt.datetime(a.detected_at)}</span>
                </div>
              </button>
              {expanded === a.id && (
                <div className="border-t border-edge/50 px-4 py-3">
                  <div className="grid gap-4 md:grid-cols-3">
                    <div>
                      <div className="label mb-1">Contributing signals</div>
                      <table className="w-full text-[11.5px]">
                        <thead><tr className="text-slate-orbit"><th className="pr-2 text-left font-normal">channel</th><th className="pr-2 text-right font-normal">observed</th><th className="pr-2 text-right font-normal">baseline p05–p95</th><th className="text-right font-normal">z</th></tr></thead>
                        <tbody>
                          {(a.contributors ?? []).map((c: any) => (
                            <tr key={c.channel} className="border-t border-edge/30">
                              <td className="py-1 text-warm">{c.channel}</td>
                              <td className="num py-1 text-right">{c.value}</td>
                              <td className="num py-1 text-right text-slate-orbit">{c.expected_p05}–{c.expected_p95}</td>
                              <td className="num py-1 text-right text-amber">{c.z}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    <div>
                      <div className="label mb-1">Evidence & model</div>
                      <div className="space-y-1 text-[11.5px] text-slate-orbit">
                        <div>Model: <span className="num text-warm">{a.model}</span></div>
                        <div>Window: {fmt.datetime(a.window?.[0])} → {fmt.datetime(a.window?.[1])}</div>
                        <div>Data quality: <span className="text-warm">{a.data_quality}</span></div>
                        <div>Data source: <span className={a.is_simulated_data ? "text-amber" : "text-warm"}>{a.is_simulated_data ? "DEMONSTRATION (simulated)" : "recorded telemetry"}</span></div>
                      </div>
                      <div className="mt-2 rounded border border-amber/20 bg-amber/5 p-2 text-[10.5px] leading-relaxed text-amber/90">{a.limitations}</div>
                    </div>
                    <div>
                      <div className="label mb-1">Recommended next action</div>
                      <p className="text-[11.5px] leading-relaxed text-warm/85">{a.recommended_action}</p>
                      <div className="mt-3 flex flex-wrap gap-1.5">
                        {a.status === "open" && <button className="btn !py-1 !text-[11px]" onClick={() => setAnomalyStatus(a.id, "acknowledged")}>Acknowledge</button>}
                        {a.status !== "resolved" && a.status !== "dismissed" && <button className="btn !py-1 !text-[11px]" onClick={() => setAnomalyStatus(a.id, "resolved")}>Mark resolved</button>}
                        {a.status !== "dismissed" && <button className="btn !py-1 !text-[11px]" onClick={() => setAnomalyStatus(a.id, "dismissed")}>Dismiss</button>}
                        <button className="btn-lime !py-1 !text-[11px]" onClick={() => raiseTask(a)}>Raise task</button>
                        <Link href={`/assets/${a.asset_id}`} className="btn !py-1 !text-[11px]"><ExternalLink size={11} /> Asset</Link>
                      </div>
                    </div>
                  </div>
                </div>
              )}
            </div>
          ))}
          <p className="text-[11px] text-slate-orbit">{data.total} anomalies · window & severity thresholds configured per deployment.</p>
        </div>
      )}
      {toast && <Toast kind={toast.kind} message={toast.msg} onClose={() => setToast(null)} />}
    </div>
  );
}
