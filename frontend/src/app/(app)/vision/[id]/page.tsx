"use client";

import { ArrowLeft, Download } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { VisionOverlay } from "@/components/VisionOverlay";
import { api, apiBlobUrl, downloadFile, fmt } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { ErrorBox, PageHeader, Section, Spinner, StatusBadge, Toast } from "@/lib/ui";

export default function InspectionDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { me } = useAuth();
  const canReview = ["owner", "admin", "plant_manager", "maintenance_engineer", "quality_inspector"].includes(me?.role ?? "");
  const [insp, setInsp] = useState<any>(null);
  const [img, setImg] = useState<string | null>(null);
  const [heat, setHeat] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [toast, setToast] = useState<{ kind: "ok" | "err"; msg: string } | null>(null);

  useEffect(() => {
    setErr(null);
    api(`/inspections/${id}`).then(async (r) => {
      setInsp(r);
      setImg(await apiBlobUrl(`/inspections/${id}/image`));
      if (r.image?.heatmap_url) setHeat(await apiBlobUrl(`/inspections/${id}/heatmap`));
    }).catch((e) => setErr(e.message));
  }, [id]);

  const review = async (verdict: string) => {
    try {
      await api(`/inspections/${id}/review`, { method: "POST", body: JSON.stringify({ verdict, notes: `Reviewed in inspection detail (${verdict}).` }) });
      setToast({ kind: "ok", msg: `Inspection ${verdict}` });
      api(`/inspections/${id}`).then(setInsp);
    } catch (e: any) {
      setToast({ kind: "err", msg: e.message });
    }
  };

  if (err) return <ErrorBox message={err} />;
  if (!insp) return <Spinner label="Loading inspection…" />;

  return (
    <div>
      <Link href="/vision" className="mb-3 inline-flex items-center gap-1 text-xs text-slate-orbit hover:text-warm"><ArrowLeft size={13} /> Vision workspace</Link>
      <PageHeader
        title={`Inspection · ${insp.asset_name}`}
        subtitle={<span className="flex flex-wrap items-center gap-2"><StatusBadge status={insp.decision} /> <span>{insp.top_label}</span><span className="num">score {insp.top_score?.toFixed(3)}</span><span>· {fmt.datetime(insp.created_at)}</span><StatusBadge status={insp.status} /></span>}
        actions={
          <>
            <button className="btn" onClick={() => downloadFile(`/inspections/${id}/export.csv`, `inspection-${id}.csv`).catch((e) => setToast({ kind: "err", msg: e.message }))}><Download size={14} /> CSV</button>
            <Link href={`/maintenance?new=1&asset=${insp.asset_id}&inspection=${insp.id}`} className="btn-lime">Raise task</Link>
          </>
        }
      />
      <div className="grid gap-4 lg:grid-cols-[1.3fr_1fr]">
        <Section title="Evidence image">
          {img && <VisionOverlay src={img} heatmapSrc={heat} boxes={insp.predictions} width={insp.image.width} height={insp.image.height} badge={<span className="badge border border-white/20 bg-black/60 text-[10px] text-warm">{insp.model_key}@{insp.model_version}</span>} />}
        </Section>
        <div className="space-y-4">
          <Section title="Provenance">
            <dl className="space-y-1.5 text-[12px]">
              {[
                ["Inspection ID", insp.id], ["Image checksum", insp.image.checksum?.slice(0, 24) + "…"],
                ["Dimensions", `${insp.image.width}×${insp.image.height}`], ["Source", insp.image.source],
                ["Model", `${insp.model_key}@${insp.model_version}`], ["Inference time", `${insp.inference_ms?.toFixed(0)} ms`],
                ["Defect regions", String(insp.defect_count)],
              ].map(([k, v]) => (
                <div key={k} className="flex justify-between gap-2"><dt className="text-slate-orbit">{k}</dt><dd className="num break-all text-right text-warm">{v}</dd></div>
              ))}
            </dl>
          </Section>
          <Section title="Human review">
            {canReview && insp.status === "open" ? (
              <div className="flex flex-wrap gap-2">
                <button className="btn-primary !py-1 !text-xs" onClick={() => review("confirmed")}>Confirm</button>
                <button className="btn !py-1 !text-xs" onClick={() => review("rejected")}>Reject</button>
                <button className="btn !py-1 !text-xs" onClick={() => review("rework")}>Rework</button>
              </div>
            ) : (
              <p className="text-[11px] text-slate-orbit">Status: <StatusBadge status={insp.status} /> — no further action available for your role or state.</p>
            )}
            {insp.reviews?.length > 0 && (
              <ul className="mt-3 space-y-1.5 border-t border-edge/40 pt-2 text-[11.5px]">
                {insp.reviews.map((r: any, i: number) => (
                  <li key={i} className="text-slate-orbit"><StatusBadge status={r.verdict} /> {r.notes} <span className="ml-1 opacity-60">{fmt.datetime(r.at)}</span></li>
                ))}
              </ul>
            )}
          </Section>
          <Section title="Image quality">
            <div className="space-y-1 text-[11.5px]">
              {Object.entries(insp.data_quality?.checks ?? {}).map(([k, v]: any) => (
                <div key={k} className="flex justify-between"><span className="text-slate-orbit">{k.replace(/_/g, " ")}</span><span className={v ? "text-teal" : "text-amber"}>{v ? "pass" : "attention"}</span></div>
              ))}
              <div className="flex justify-between"><span className="text-slate-orbit">brightness / contrast</span><span className="num">{insp.data_quality?.mean_brightness} / {insp.data_quality?.contrast_std}</span></div>
              {(insp.data_quality?.warnings ?? []).map((w: string, i: number) => <p key={i} className="text-amber">{w}</p>)}
            </div>
          </Section>
        </div>
      </div>
      {toast && <Toast kind={toast.kind} message={toast.msg} onClose={() => setToast(null)} />}
    </div>
  );
}
