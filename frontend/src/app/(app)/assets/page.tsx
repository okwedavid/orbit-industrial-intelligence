"use client";

import { Download, Plus, Search, Upload } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { api, downloadFile, fmt } from "@/lib/api";
import { DemoBadge, Empty, ErrorBox, PageHeader, Spinner, StatusBadge, StatusDot, Toast } from "@/lib/ui";

export default function AssetsPage() {
  const [data, setData] = useState<any>(null);
  const [facilities, setFacilities] = useState<any[]>([]);
  const [lines, setLines] = useState<any[]>([]);
  const [q, setQ] = useState("");
  const [facilityId, setFacilityId] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [err, setErr] = useState<string | null>(null);
  const [toast, setToast] = useState<{ kind: "ok" | "err"; msg: string } | null>(null);
  const [showNew, setShowNew] = useState(false);
  const [form, setForm] = useState<any>({ name: "", asset_tag: "", category: "Pump", facility_id: "", production_line_id: "", manufacturer: "", model: "", status: "operational", location: "" });
  const fileRef = useRef<HTMLInputElement>(null);

  const load = () => {
    setErr(null);
    const params = new URLSearchParams({ page: String(page), page_size: "25", sort: "name" });
    if (q) params.set("q", q);
    if (facilityId) params.set("facility_id", facilityId);
    if (status) params.set("status", status);
    api(`/assets?${params}`).then(setData).catch((e) => setErr(e.message));
  };

  useEffect(load, [q, facilityId, status, page]);
  useEffect(() => {
    api<any>("/facilities?page_size=100").then((r) => setFacilities(r.items)).catch(() => {});
    api<any>("/production-lines?page_size=200").then((r) => setLines(r.items)).catch(() => {});
  }, []);

  const create = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api("/assets", {
        method: "POST",
        body: JSON.stringify({
          ...form,
          production_line_id: form.production_line_id || null,
          maintenance_interval_days: form.maintenance_interval_days ? Number(form.maintenance_interval_days) : null,
        }),
      });
      setShowNew(false);
      setToast({ kind: "ok", msg: "Machine registered" });
      load();
    } catch (e: any) {
      setToast({ kind: "err", msg: e.message });
    }
  };

  const importCsv = async (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    try {
      const res = await api<any>("/assets/import/csv", { method: "POST", body: fd });
      setToast({ kind: res.rejected ? "err" : "ok", msg: `Imported ${res.created} assets, rejected ${res.rejected}${res.error_total ? ` (first error: row ${res.errors[0]?.row}: ${res.errors[0]?.error})` : ""}` });
      load();
    } catch (e: any) {
      setToast({ kind: "err", msg: e.message });
    }
  };

  const facLines = lines.filter((l) => !form.facility_id || l.facility_id === form.facility_id);

  return (
    <div>
      <PageHeader
        title="Asset registry"
        subtitle="Machines across your facilities. Each asset links inspections, telemetry, anomalies and maintenance history."
        actions={
          <>
            <button className="btn" onClick={() => downloadFile("/assets/export/csv", "orbit-assets.csv").catch((e) => setToast({ kind: "err", msg: e.message }))}>
              <Download size={14} /> Export CSV
            </button>
            <button className="btn" onClick={() => fileRef.current?.click()}>
              <Upload size={14} /> Import CSV
            </button>
            <input ref={fileRef} type="file" accept=".csv" className="hidden" onChange={(e) => e.target.files?.[0] && importCsv(e.target.files[0])} />
            <button className="btn-primary" onClick={() => setShowNew(true)}>
              <Plus size={14} /> New machine
            </button>
          </>
        }
      />

      {showNew && (
        <form onSubmit={create} className="card card-pad mb-4 grid gap-3 md:grid-cols-3">
          <label className="block"><span className="label mb-1 block">Name</span><input className="input" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
          <label className="block"><span className="label mb-1 block">Asset tag</span><input className="input" required value={form.asset_tag} onChange={(e) => setForm({ ...form, asset_tag: e.target.value })} placeholder="PMP-001" /></label>
          <label className="block"><span className="label mb-1 block">Category</span>
            <select className="select" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
              {["Pump", "Motor", "Compressor", "Conveyor", "CNC Equipment", "Industrial Fan", "Hydraulic Equipment", "Bearings", "Other"].map((c) => <option key={c}>{c}</option>)}
            </select>
          </label>
          <label className="block"><span className="label mb-1 block">Facility</span>
            <select className="select" required value={form.facility_id} onChange={(e) => setForm({ ...form, facility_id: e.target.value, production_line_id: "" })}>
              <option value="">Select facility…</option>
              {facilities.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
            </select>
          </label>
          <label className="block"><span className="label mb-1 block">Production line</span>
            <select className="select" value={form.production_line_id} onChange={(e) => setForm({ ...form, production_line_id: e.target.value })}>
              <option value="">Unassigned</option>
              {facLines.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}
            </select>
          </label>
          <label className="block"><span className="label mb-1 block">Status</span>
            <select className="select" value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}>
              {["operational", "idle", "under_review", "maintenance"].map((s) => <option key={s}>{s}</option>)}
            </select>
          </label>
          <label className="block"><span className="label mb-1 block">Manufacturer</span><input className="input" value={form.manufacturer} onChange={(e) => setForm({ ...form, manufacturer: e.target.value })} /></label>
          <label className="block"><span className="label mb-1 block">Model</span><input className="input" value={form.model} onChange={(e) => setForm({ ...form, model: e.target.value })} /></label>
          <label className="block"><span className="label mb-1 block">Location</span><input className="input" value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} placeholder="Cell A1" /></label>
          <div className="md:col-span-3 flex justify-end gap-2">
            <button type="button" className="btn" onClick={() => setShowNew(false)}>Cancel</button>
            <button className="btn-primary">Register machine</button>
          </div>
        </form>
      )}

      <div className="mb-3 flex flex-wrap gap-2">
        <div className="relative min-w-[200px] flex-1">
          <Search size={14} className="pointer-events-none absolute left-2.5 top-2.5 text-slate-orbit" />
          <input className="input pl-8" placeholder="Search name, tag, serial, manufacturer…" value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} aria-label="Search assets" />
        </div>
        <select className="select !w-auto" value={facilityId} onChange={(e) => { setFacilityId(e.target.value); setPage(1); }} aria-label="Filter by facility">
          <option value="">All facilities</option>
          {facilities.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
        </select>
        <select className="select !w-auto" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }} aria-label="Filter by status">
          <option value="">All statuses</option>
          {["operational", "idle", "under_review", "maintenance", "decommissioned"].map((s) => <option key={s}>{s}</option>)}
        </select>
      </div>

      {err && <ErrorBox message={err} onRetry={load} />}
      {!data && !err && <Spinner />}
      {data && data.items.length === 0 && <Empty title="No machines found" hint="Adjust your filters or register the first machine for this plant." action={<button className="btn-primary" onClick={() => setShowNew(true)}><Plus size={14} /> New machine</button>} />}
      {data && data.items.length > 0 && (
        <div className="card overflow-hidden">
          <table className="w-full">
            <thead className="border-b border-edge/60 bg-panel2/60">
              <tr>
                <th className="th">Machine</th>
                <th className="th">Tag</th>
                <th className="th">Category</th>
                <th className="th">Status</th>
                <th className="th hidden md:table-cell">Manufacturer / model</th>
                <th className="th hidden lg:table-cell">Installed</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-edge/40">
              {data.items.map((a: any) => (
                <tr key={a.id} className="row-hover">
                  <td className="td">
                    <Link href={`/assets/${a.id}`} className="font-medium text-warm hover:text-teal">{a.name}</Link> {a.is_demo && <DemoBadge small />}
                  </td>
                  <td className="td num text-[12px] text-slate-orbit">{a.asset_tag}</td>
                  <td className="td">{a.category ?? "—"}</td>
                  <td className="td"><span className="flex items-center gap-1.5"><StatusDot status={a.status} /><span className="capitalize">{a.status.replace(/_/g, " ")}</span></span></td>
                  <td className="td hidden md:table-cell text-slate-orbit">{[a.manufacturer, a.model].filter(Boolean).join(" · ") || "—"}</td>
                  <td className="td hidden lg:table-cell text-slate-orbit">{fmt.date(a.installed_on)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="flex items-center justify-between border-t border-edge/60 px-3 py-2 text-[11px] text-slate-orbit">
            <span>{data.total} machines</span>
            <div className="flex gap-1">
              <button className="btn !py-1 !text-xs" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Prev</button>
              <button className="btn !py-1 !text-xs" disabled={page * 25 >= data.total} onClick={() => setPage((p) => p + 1)}>Next</button>
            </div>
          </div>
        </div>
      )}
      {toast && <Toast kind={toast.kind} message={toast.msg} onClose={() => setToast(null)} />}
    </div>
  );
}
