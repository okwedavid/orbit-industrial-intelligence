"use client";

import { Camera, CheckCircle2, Gauge, History, ScanLine, ShieldAlert, Upload } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { VisionOverlay } from "@/components/VisionOverlay";
import { api, apiBlobUrl, fmt } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { DemoBadge, Empty, ErrorBox, PageHeader, Section, Spinner, StatusBadge, Toast } from "@/lib/ui";

export default function VisionPage() {
  return (
    <Suspense fallback={<Spinner />}>
      <VisionWorkspace />
    </Suspense>
  );
}

function VisionWorkspace() {
  const search = useSearchParams();
  const { me } = useAuth();
  const canInspect = ["owner", "admin", "plant_manager", "maintenance_engineer", "quality_inspector"].includes(me?.role ?? "");
  const [assets, setAssets] = useState<any[]>([]);
  const [profiles, setProfiles] = useState<any[]>([]);
  const [history, setHistory] = useState<any[]>([]);
  const [assetId, setAssetId] = useState(search.get("asset") ?? "");
  const [profileId, setProfileId] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [result, setResult] = useState<any>(null);
  const [resultImg, setResultImg] = useState<string | null>(null);
  const [resultHeat, setResultHeat] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [toast, setToast] = useState<{ kind: "ok" | "err"; msg: string } | null>(null);
  const [models, setModels] = useState<any[]>([]);
  const fileRef = useRef<HTMLInputElement>(null);
  const dropRef = useRef<HTMLDivElement>(null);

  const loadHistory = () => api<any>("/inspections?page_size=12").then((r) => setHistory(r.items)).catch(() => {});
  useEffect(() => {
    api<any>("/assets?page_size=200").then((r) => {
      setAssets(r.items);
      if (!search.get("asset") && r.items.length) setAssetId(r.items[0].id);
    }).catch(() => {});
    api<any>("/inspection-profiles").then((r) => { setProfiles(r); if (r.length) setProfileId(r[0].id); }).catch(() => {});
    api<any>("/models").then((r) => setModels(r.filter((m: any) => m.task.startsWith("vision")))).catch(() => {});
    loadHistory();
  }, []);

  useEffect(() => {
    if (!file) { setPreviewUrl(null); return; }
    const url = URL.createObjectURL(file);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault();
    const f = e.dataTransfer.files?.[0];
    if (f) setFile(f);
  };

  const run = async () => {
    if (!file || !assetId) return;
    setErr(null);
    setBusy(true);
    setResult(null);
    try {
      const fd = new FormData();
      fd.append("asset_id", assetId);
      fd.append("file", file);
      if (profileId) fd.append("profile_id", profileId);
      const res = await api<any>("/inspections", { method: "POST", body: fd });
      setResult(res);
      const [img, heat] = await Promise.all([
        apiBlobUrl(`/inspections/${res.id}/image`),
        res.image.heatmap_url ? apiBlobUrl(`/inspections/${res.id}/heatmap`) : Promise.resolve(null),
      ]);
      setResultImg(img);
      setResultHeat(heat);
      loadHistory();
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  const review = async (verdict: "confirmed" | "rejected" | "rework", notes?: string) => {
    if (!result) return;
    try {
      await api(`/inspections/${result.id}/review`, { method: "POST", body: JSON.stringify({ verdict, notes: notes ?? (verdict === "confirmed" ? "Confirmed by inspector." : "Rejected by inspector.") }) });
      setToast({ kind: "ok", msg: `Inspection ${verdict}` });
      setResult({ ...result, status: verdict === "confirmed" ? "confirmed" : verdict === "rejected" ? "rejected" : "reworked" });
      loadHistory();
    } catch (e: any) {
      setToast({ kind: "err", msg: e.message });
    }
  };

  const model = models[0];
  const selectedAsset = assets.find((a) => a.id === assetId);

  return (
    <div>
      <PageHeader
        title="Vision inspection"
        subtitle="Upload a part image, run the registered model, and review the evidence. Every inspection stores the image checksum, model version, thresholds and a human review trail."
      />

      <div className="grid gap-4 xl:grid-cols-[420px_1fr]">
        <div className="space-y-4">
          <Section title="1 · Inspection setup">
            <div className="space-y-3">
              <label className="block">
                <span className="label mb-1 block">Machine</span>
                <select className="select" value={assetId} onChange={(e) => setAssetId(e.target.value)} aria-label="Select machine">
                  <option value="">Select machine…</option>
                  {assets.map((a) => <option key={a.id} value={a.id}>{a.name} · {a.asset_tag}</option>)}
                </select>
              </label>
              <label className="block">
                <span className="label mb-1 block">Inspection profile</span>
                <select className="select" value={profileId} onChange={(e) => setProfileId(e.target.value)} aria-label="Select profile">
                  {profiles.length === 0 && <option value="">Default profile</option>}
                  {profiles.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                </select>
              </label>
              {profiles.find((p) => p.id === profileId) && (
                <p className="text-[11px] leading-relaxed text-slate-orbit">
                  {profiles.find((p) => p.id === profileId)?.description}
                </p>
              )}
            </div>
          </Section>

          <Section title="2 · Image">
            <div
              ref={dropRef}
              onDrop={onDrop}
              onDragOver={(e) => e.preventDefault()}
              className="flex cursor-pointer flex-col items-center justify-center gap-2 rounded-md border border-dashed border-edge bg-graphite/40 px-4 py-8 text-center hover:border-teal/50"
              onClick={() => fileRef.current?.click()}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => e.key === "Enter" && fileRef.current?.click()}
            >
              {previewUrl ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={previewUrl} alt="Selected part" className="max-h-44 rounded" />
              ) : (
                <>
                  <Upload size={20} className="text-slate-orbit" />
                  <div className="text-[13px] text-warm">Drop an image or click to browse</div>
                  <div className="text-[11px] text-slate-orbit">JPEG · PNG · WebP · up to 12 MB</div>
                </>
              )}
              <input ref={fileRef} type="file" accept="image/jpeg,image/png,image/webp" className="hidden" onChange={(e) => { setFile(e.target.files?.[0] ?? null); setResult(null); }} />
            </div>
            <div className="mt-3 flex gap-2">
              <button className="btn-primary flex-1" disabled={!file || !assetId || busy || !canInspect} onClick={run}>
                <ScanLine size={15} /> {busy ? "Running model…" : "Run inspection"}
              </button>
              {file && <button className="btn" onClick={() => { setFile(null); setResult(null); }}>Clear</button>}
            </div>
            {!canInspect && <p className="mt-2 text-[11px] text-amber">Your role cannot run inspections. Ask an admin for inspector or engineer access.</p>}
            {err && <div className="mt-3"><ErrorBox message={err} /></div>}
          </Section>

          <Section title="Model provenance" right={<Link href="/admin#models" className="text-[11px] link">Registry</Link>}>
            {model ? (
              <div className="space-y-1.5 text-[12px]">
                <div className="flex justify-between"><span className="text-slate-orbit">Model</span><span className="num">{model.key}@{model.version}</span></div>
                <div className="flex justify-between"><span className="text-slate-orbit">Task</span><span className="text-right">{model.task.replace(/_/g, " ")}</span></div>
                <div className="flex justify-between"><span className="text-slate-orbit">Dataset</span><span className="text-right">{model.provenance?.dataset?.name ?? "—"}</span></div>
                <div className="flex justify-between"><span className="text-slate-orbit">Licence</span><span className="text-right">{model.provenance?.dataset?.licence ?? "—"}</span></div>
                <div className="flex justify-between"><span className="text-slate-orbit">Test AUROC</span><span className="num">{model.metrics?.image_auroc ?? "—"}</span></div>
                <div className="flex justify-between"><span className="text-slate-orbit">F1 (test)</span><span className="num">{model.metrics?.decision?.f1 ?? "—"}</span></div>
                <div className="flex justify-between"><span className="text-slate-orbit">Latency</span><span className="num">{model.provenance?.performance?.inference_ms_mean_cpu ? `${model.provenance.performance.inference_ms_mean_cpu} ms` : "—"}</span></div>
                <p className="mt-2 border-t border-edge/40 pt-2 text-[10.5px] leading-relaxed text-slate-orbit">{model.limitations}</p>
              </div>
            ) : (
              <p className="text-xs text-slate-orbit">No vision model registered. Train one with <code className="num">make train</code>.</p>
            )}
          </Section>
        </div>

        <div className="space-y-4">
          {!result && !busy && (
            <div className="card p-6">
              <Empty
                icon={<Camera size={24} />}
                title="No inspection result yet"
                hint="Choose a machine, drop a part image, and run the registered model. Results show the decision, per-class confidence, defect regions and the exact model version used."
              />
            </div>
          )}
          {busy && <div className="card p-8"><Spinner label="Running inference and writing evidence record…" /></div>}

          {result && (
            <>
              <div className="card">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-edge/60 px-4 py-2.5">
                  <div className="flex items-center gap-2">
                    <StatusBadge status={result.decision} label={result.decision.toUpperCase()} />
                    {result.severity && <StatusBadge status={result.severity} />}
                    <span className="text-[13px] font-medium text-warm">{result.top_label}</span>
                    <span className="num text-[11px] text-slate-orbit">defect score {result.top_score?.toFixed(3)}</span>
                  </div>
                  <div className="flex items-center gap-2 text-[11px] text-slate-orbit">
                    <span className="num">{result.inference_ms?.toFixed(0)} ms</span>
                    <span className="num">{result.model_key}@{result.model_version}</span>
                  </div>
                </div>
                <div className="grid gap-4 p-4 lg:grid-cols-[1.2fr_1fr]">
                  <div>
                    {resultImg ? (
                      <VisionOverlay src={resultImg} heatmapSrc={resultHeat} boxes={result.predictions} width={result.image.width} height={result.image.height} />
                    ) : <Spinner />}
                    <div className="mt-2 flex flex-wrap items-center gap-3 text-[10.5px] text-slate-orbit">
                      <span className="num">sha256 {result.image.checksum.slice(0, 16)}…</span>
                      <span>{result.image.width}×{result.image.height}</span>
                      <span>{result.defect_count} region(s)</span>
                      <a className="link" href={`/api/v1/inspections/${result.id}/export.csv`} onClick={async (e) => { e.preventDefault(); const { downloadFile } = await import("@/lib/api"); downloadFile(`/inspections/${result.id}/export.csv`, `inspection-${result.id}.csv`); }}>Export CSV</a>
                    </div>
                  </div>
                  <div>
                    <div className="label mb-1.5">Class confidences</div>
                    <div className="space-y-1.5">
                      {Object.entries(result.overlay?.class_probs ?? {}).map(([c, p]: any) => (
                        <div key={c}>
                          <div className="flex justify-between text-[11px]"><span className={c === "normal" ? "text-slate-orbit" : "text-warm"}>{c}</span><span className="num text-slate-orbit">{(p * 100).toFixed(1)}%</span></div>
                          <div className="h-1 overflow-hidden rounded bg-white/5"><div className="h-full" style={{ width: `${p * 100}%`, background: c === result.top_label ? "#E46D56" : "#19B7A5", opacity: c === result.top_label ? 1 : 0.55 }} /></div>
                        </div>
                      ))}
                    </div>
                    <div className="mt-4 rounded border border-edge/60 bg-graphite/40 p-2.5">
                      <div className="label mb-1">Image quality checks</div>
                      {Object.entries(result.data_quality?.checks ?? {}).map(([k, ok]: any) => (
                        <div key={k} className="flex items-center justify-between text-[11px]">
                          <span className="text-slate-orbit">{k.replace(/_/g, " ")}</span>
                          <span className={ok ? "text-teal" : "text-amber"}>{ok ? "pass" : "attention"}</span>
                        </div>
                      ))}
                      {(result.data_quality?.warnings ?? []).map((w: string, i: number) => (
                        <p key={i} className="mt-1 flex items-start gap-1 text-[10.5px] text-amber"><ShieldAlert size={11} className="mt-0.5 shrink-0" />{w}</p>
                      ))}
                    </div>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2 border-t border-edge/60 px-4 py-3">
                  <span className="text-[11px] text-slate-orbit">Human review required:</span>
                  <button className="btn-primary !py-1 !text-xs" onClick={() => review("confirmed")} disabled={result.status !== "open"}><CheckCircle2 size={13} /> Confirm finding</button>
                  <button className="btn !py-1 !text-xs" onClick={() => review("rejected")} disabled={result.status !== "open"}>Reject</button>
                  <button className="btn !py-1 !text-xs" onClick={() => review("rework")} disabled={result.status !== "open"}>Mark rework</button>
                  <Link href={`/maintenance?new=1&asset=${result.asset_id}&inspection=${result.id}`} className="btn-lime !py-1 !text-xs">Raise maintenance task</Link>
                  <span className="ml-auto text-[11px] text-slate-orbit">Status: <StatusBadge status={result.status} /></span>
                </div>
              </div>
              <p className="text-[11px] leading-relaxed text-slate-orbit">
                <Gauge size={11} className="mr-1 inline" />
                Decision thresholds: {JSON.stringify(result.overlay?.thresholds)} — tuned on the validation split, frozen for the test set.
                Model trained on the MSDD metal-surface dataset; performance on other materials, lighting and cameras is not validated.
                This output is a screening aid, not a certificate of quality.
              </p>
            </>
          )}

          <Section title="Recent inspections" right={<span className="text-[11px] text-slate-orbit">{history.length} shown</span>}>
            {history.length === 0 ? <p className="text-xs text-slate-orbit">No inspections yet.</p> : (
              <ul className="divide-y divide-edge/40">
                {history.map((h) => (
                  <li key={h.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                    <div className="flex items-center gap-2 text-[12.5px]">
                      <StatusBadge status={h.decision} />
                      <Link className="text-warm hover:text-teal" href={`/vision/${h.id}`}>{h.asset_name}</Link>
                      <span className="text-slate-orbit">{h.top_label}</span>
                      <span className="num text-[11px] text-slate-orbit">{h.top_score?.toFixed(2)}</span>
                      {h.image?.is_demo && <DemoBadge small />}
                    </div>
                    <div className="flex items-center gap-2 text-[11px] text-slate-orbit"><span>{h.status}</span><span>{fmt.datetime(h.created_at)}</span></div>
                  </li>
                ))}
              </ul>
            )}
          </Section>
        </div>
      </div>
      {toast && <Toast kind={toast.kind} message={toast.msg} onClose={() => setToast(null)} />}
    </div>
  );
}
