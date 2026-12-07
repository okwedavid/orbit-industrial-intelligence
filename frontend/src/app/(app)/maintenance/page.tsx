"use client";

import { AlertTriangle, Plus, Wrench } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { api, fmt } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { DemoBadge, Empty, ErrorBox, PageHeader, Spinner, StatusBadge, Toast } from "@/lib/ui";

export default function MaintenancePage() {
  return (
    <Suspense fallback={<Spinner />}>
      <TaskCentre />
    </Suspense>
  );
}

function TaskCentre() {
  const search = useSearchParams();
  const { me } = useAuth();
  const [data, setData] = useState<any>(null);
  const [assets, setAssets] = useState<any[]>([]);
  const [members, setMembers] = useState<any[]>([]);
  const [status, setStatus] = useState("active");
  const [priority, setPriority] = useState("");
  const [overdue, setOverdue] = useState(false);
  const [showNew, setShowNew] = useState(search.get("new") === "1");
  const [err, setErr] = useState<string | null>(null);
  const [toast, setToast] = useState<{ kind: "ok" | "err"; msg: string } | null>(null);
  const [form, setForm] = useState<any>({
    asset_id: search.get("asset") ?? "", inspection_id: search.get("inspection") ?? "", anomaly_id: "",
    title: "", description: "", priority: "medium", assignee_id: "", due_date: "",
  });

  const load = () => {
    setErr(null);
    const p = new URLSearchParams({ page_size: "50", sort: "-created_at" });
    if (status) p.set("status", status);
    if (priority) p.set("priority", priority);
    if (overdue) p.set("overdue", "true");
    api(`/tasks?${p}`).then(setData).catch((e) => setErr(e.message));
  };
  useEffect(load, [status, priority, overdue]);
  useEffect(() => {
    api<any>("/assets?page_size=200").then((r) => setAssets(r.items)).catch(() => {});
    api<any>("/admin/members").then(setMembers).catch(() => {});
  }, []);

  const create = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const body = {
        ...form,
        anomaly_id: form.anomaly_id || null,
        inspection_id: form.inspection_id || null,
        assignee_id: form.assignee_id || null,
        due_date: form.due_date ? new Date(form.due_date).toISOString() : null,
      };
      const r = await api<any>("/tasks", { method: "POST", body: JSON.stringify(body) });
      setToast({ kind: "ok", msg: `Task ${r.ref} created` });
      setShowNew(false);
      setForm({ ...form, title: "", description: "" });
      load();
    } catch (e: any) {
      setToast({ kind: "err", msg: e.message });
    }
  };

  return (
    <div>
      <PageHeader
        title="Maintenance task centre"
        subtitle="Confirmed findings and reviewed anomalies become tracked human work: assignment, status workflow, comments and an audit trail. ORBIT never dispatches or executes machine actions."
        actions={<button className="btn-primary" onClick={() => setShowNew((v) => !v)}><Plus size={14} /> New task</button>}
      />

      {showNew && (
        <form onSubmit={create} className="card card-pad mb-4 grid gap-3 md:grid-cols-2">
          <label className="block md:col-span-2"><span className="label mb-1 block">Title</span><input className="input" required minLength={3} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="e.g. Replace CP-200 bearing seal" /></label>
          <label className="block"><span className="label mb-1 block">Machine</span>
            <select className="select" required value={form.asset_id} onChange={(e) => setForm({ ...form, asset_id: e.target.value })}>
              <option value="">Select machine…</option>
              {assets.map((a) => <option key={a.id} value={a.id}>{a.name} · {a.asset_tag}</option>)}
            </select>
          </label>
          <label className="block"><span className="label mb-1 block">Priority</span>
            <select className="select" value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })}>
              {["low", "medium", "high", "critical"].map((p) => <option key={p}>{p}</option>)}
            </select>
          </label>
          <label className="block"><span className="label mb-1 block">Assign to</span>
            <select className="select" value={form.assignee_id} onChange={(e) => setForm({ ...form, assignee_id: e.target.value })}>
              <option value="">Unassigned</option>
              {members.map((m) => <option key={m.id} value={m.id}>{m.full_name} ({m.role.replace(/_/g, " ")})</option>)}
            </select>
          </label>
          <label className="block"><span className="label mb-1 block">Due date</span><input className="input" type="date" value={form.due_date} onChange={(e) => setForm({ ...form, due_date: e.target.value })} /></label>
          <label className="block md:col-span-2"><span className="label mb-1 block">Description</span><textarea className="input min-h-[72px]" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} placeholder="What needs doing, safety notes, parts…" /></label>
          <div className="flex justify-end gap-2 md:col-span-2">
            <button type="button" className="btn" onClick={() => setShowNew(false)}>Cancel</button>
            <button className="btn-primary">Create task</button>
          </div>
        </form>
      )}

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <select className="select !w-auto" value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filter status">
          <option value="active">Active (open → awaiting parts)</option>
          <option value="">All statuses</option>
          {["open", "acknowledged", "in_progress", "awaiting_parts", "resolved", "closed", "rejected"].map((s) => <option key={s}>{s}</option>)}
        </select>
        <select className="select !w-auto" value={priority} onChange={(e) => setPriority(e.target.value)} aria-label="Filter priority">
          <option value="">All priorities</option>
          {["critical", "high", "medium", "low"].map((p) => <option key={p}>{p}</option>)}
        </select>
        <label className="flex cursor-pointer items-center gap-2 text-[12px] text-slate-orbit">
          <input type="checkbox" checked={overdue} onChange={(e) => setOverdue(e.target.checked)} className="accent-amber" /> Overdue only
        </label>
      </div>

      {err && <ErrorBox message={err} onRetry={load} />}
      {!data && !err && <Spinner />}
      {data && data.items.length === 0 && <Empty icon={<Wrench size={22} />} title="No tasks match" hint="Create a task manually, or raise one from a confirmed inspection or anomaly." action={<button className="btn-primary" onClick={() => setShowNew(true)}><Plus size={14} /> New task</button>} />}
      {data && data.items.length > 0 && (
        <div className="card overflow-hidden">
          <table className="w-full">
            <thead className="border-b border-edge/60 bg-panel2/60"><tr>
              <th className="th">Ref</th><th className="th">Task</th><th className="th hidden md:table-cell">Machine</th>
              <th className="th">Priority</th><th className="th">Status</th><th className="th hidden lg:table-cell">Assignee</th><th className="th">Due</th>
            </tr></thead>
            <tbody className="divide-y divide-edge/40">
              {data.items.map((t: any) => (
                <tr key={t.id} className="row-hover">
                  <td className="td num text-[12px] text-slate-orbit">{t.ref}</td>
                  <td className="td"><Link href={`/maintenance/${t.id}`} className="font-medium text-warm hover:text-teal">{t.title}</Link> {t.is_demo && <DemoBadge small />}</td>
                  <td className="td hidden md:table-cell text-slate-orbit">{t.asset_name}</td>
                  <td className="td"><StatusBadge status={t.priority} /></td>
                  <td className="td"><StatusBadge status={t.status} /></td>
                  <td className="td hidden lg:table-cell text-slate-orbit">{t.assignee?.name ?? "—"}</td>
                  <td className="td">
                    <span className={t.is_overdue ? "flex items-center gap-1 text-coral" : "text-slate-orbit"}>
                      {t.is_overdue && <AlertTriangle size={12} />}{fmt.date(t.due_date)}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {toast && <Toast kind={toast.kind} message={toast.msg} onClose={() => setToast(null)} />}
    </div>
  );
}
