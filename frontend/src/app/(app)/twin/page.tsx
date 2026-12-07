"use client";

import { Factory, Move3d, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { TwinScene, type TwinObject } from "@/components/TwinScene";
import { api, fmt } from "@/lib/api";
import { DemoBadge, Empty, ErrorBox, PageHeader, Spinner, StatusBadge } from "@/lib/ui";

export default function TwinPage() {
  const [layouts, setLayouts] = useState<any[]>([]);
  const [layoutId, setLayoutId] = useState("");
  const [layout, setLayout] = useState<any>(null);
  const [selected, setSelected] = useState<TwinObject | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [lineFilter, setLineFilter] = useState("");

  useEffect(() => {
    api<any[]>("/twin/layouts").then((r) => {
      setLayouts(r);
      if (r.length) setLayoutId(r[0].id);
    }).catch((e) => setErr(e.message));
  }, []);

  useEffect(() => {
    if (!layoutId) return;
    setLayout(null);
    setErr(null);
    api(`/twin/layouts/${layoutId}`).then(setLayout).catch((e) => setErr(e.message));
  }, [layoutId]);

  if (err) return <ErrorBox message={err} onRetry={() => window.location.reload()} />;

  const objects: TwinObject[] = (layout?.objects ?? []).filter((o: TwinObject) => !lineFilter || o.line_name === lineFilter);
  const lines = Array.from(new Set((layout?.objects ?? []).map((o: TwinObject) => o.line_name).filter(Boolean)));

  return (
    <div>
      <PageHeader
        title="Digital twin"
        subtitle="A live 3D view of the plant floor. Machine colours reflect recorded status; pulsing machines have open high or critical anomalies. Clicking a machine opens its real asset record."
        actions={
          <>
            <select className="select !w-auto" value={layoutId} onChange={(e) => setLayoutId(e.target.value)} aria-label="Layout">
              {layouts.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
            </select>
            {lines.length > 0 && (
              <select className="select !w-auto" value={lineFilter} onChange={(e) => setLineFilter(e.target.value)} aria-label="Filter line">
                <option value="">All lines</option>
                {lines.map((l) => <option key={l as string}>{l as string}</option>)}
              </select>
            )}
          </>
        }
      />

      {!layout && !err && <div className="card p-8"><Spinner label="Loading twin layout…" /></div>}
      {layout && objects.length === 0 && (
        <Empty icon={<Factory size={22} />} title="No machines placed yet" hint="A layout with machine placements is required for the twin. Run the demo seed, or place machines via the twin API." />
      )}

      {layout && objects.length > 0 && (
        <div className="grid gap-4 xl:grid-cols-[1fr_320px]">
          <div className="card overflow-hidden" style={{ height: "calc(100vh - 190px)", minHeight: 480 }}>
            <TwinScene objects={objects} widthM={layout.width_m} depthM={layout.depth_m} onSelect={setSelected} />
          </div>
          <div className="space-y-3">
            <div className="card card-pad">
              <div className="label mb-1 flex items-center gap-1.5"><Move3d size={12} /> Layout</div>
              <div className="text-[12px] text-warm">{layout.name} {layout.facility?.is_demo && <DemoBadge small />}</div>
              <div className="mt-1 text-[11px] text-slate-orbit">{layout.width_m} m × {layout.depth_m} m · {objects.length} machines</div>
              <div className="mt-3 grid grid-cols-2 gap-1.5 text-[10.5px] text-slate-orbit">
                {[["operational", "Operational"], ["under_review", "Under review"], ["maintenance", "Maintenance"], ["idle", "Idle"]].map(([k, label]) => (
                  <span key={k} className="flex items-center gap-1.5"><i className="status-dot" style={{ background: k === "operational" ? "#19B7A5" : k === "under_review" ? "#E5A93D" : k === "maintenance" ? "#E46D56" : "#718083" }} />{label}</span>
                ))}
              </div>
            </div>

            {selected ? (
              <div className="card card-pad">
                <div className="mb-2 flex items-start justify-between">
                  <div>
                    <div className="text-[13px] font-semibold text-warm">{selected.name}</div>
                    <div className="num text-[11px] text-slate-orbit">{selected.asset_tag} · {selected.line_name ?? "unassigned"}</div>
                  </div>
                  <button onClick={() => setSelected(null)} aria-label="Close"><X size={14} className="text-slate-orbit" /></button>
                </div>
                <div className="space-y-1.5 text-[12px]">
                  <div className="flex justify-between"><span className="text-slate-orbit">Status</span><StatusBadge status={selected.status} /></div>
                  <div className="flex justify-between"><span className="text-slate-orbit">Open anomalies</span><span className={selected.open_anomalies ? "text-coral" : "text-warm"}>{selected.open_anomalies}{selected.worst_severity ? ` (worst: ${selected.worst_severity})` : ""}</span></div>
                  <div className="flex justify-between"><span className="text-slate-orbit">Open tasks</span><span className="text-warm">{selected.open_tasks}</span></div>
                  <div className="flex justify-between"><span className="text-slate-orbit">Last inspection</span><span className="text-warm">{selected.last_inspection ? `${selected.last_inspection.decision} · ${fmt.datetime(selected.last_inspection.at)}` : "—"}</span></div>
                </div>
                <div className="mt-3 flex gap-2">
                  <Link href={`/assets/${selected.asset_id}`} className="btn-primary flex-1 !py-1 !text-xs">Open asset</Link>
                  <Link href={`/vision?asset=${selected.asset_id}`} className="btn !py-1 !text-xs">Inspect</Link>
                </div>
              </div>
            ) : (
              <div className="card card-pad text-[11.5px] leading-relaxed text-slate-orbit">
                Click a machine to inspect it. The twin reads live asset records — changing a machine&apos;s status on its asset page is reflected here after refresh. Layouts use a simple sample arrangement where no floor plan exists; placement is editable via the twin API.
              </div>
            )}

            <div className="card">
              <div className="border-b border-edge/60 px-3 py-2 text-[11px] font-semibold text-warm">Machines on floor</div>
              <ul className="max-h-64 divide-y divide-edge/40 overflow-y-auto">
                {objects.map((o) => (
                  <li key={o.id}>
                    <button className="flex w-full items-center justify-between px-3 py-1.5 text-left hover:bg-white/[0.03]" onClick={() => setSelected(o)}>
                      <span className="flex items-center gap-1.5 text-[11.5px] text-warm"><i className="status-dot" style={{ background: o.worst_severity === "critical" || o.worst_severity === "high" ? "#E46D56" : o.status === "operational" ? "#19B7A5" : "#718083" }} />{o.name}</span>
                      <span className="num text-[10px] text-slate-orbit">{o.open_anomalies ? `${o.open_anomalies}⚠` : ""}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
