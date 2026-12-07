"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { api, fmt } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { ErrorBox, PageHeader, Section, Spinner, StatusBadge, Toast } from "@/lib/ui";

const STATUS_LABEL: Record<string, string> = {
  acknowledged: "Acknowledge",
  in_progress: "Start work",
  awaiting_parts: "Awaiting parts",
  resolved: "Mark resolved",
  closed: "Close",
  rejected: "Reject",
};

export default function TaskDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { me } = useAuth();
  const [task, setTask] = useState<any>(null);
  const [members, setMembers] = useState<any[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [comment, setComment] = useState("");
  const [resolution, setResolution] = useState("");
  const [rejection, setRejection] = useState("");
  const [toast, setToast] = useState<{ kind: "ok" | "err"; msg: string } | null>(null);

  const load = () => {
    setErr(null);
    api(`/tasks/${id}`).then(setTask).catch((e) => setErr(e.message));
    api<any>("/admin/members").then(setMembers).catch(() => {});
  };
  useEffect(load, [id]);

  const update = async (patch: any) => {
    try {
      await api(`/tasks/${id}`, { method: "PATCH", body: JSON.stringify(patch) });
      setToast({ kind: "ok", msg: "Task updated" });
      load();
    } catch (e: any) {
      setToast({ kind: "err", msg: e.message });
    }
  };

  const transition = (status: string) => {
    const patch: any = { status };
    if (status === "resolved" && resolution) patch.resolution_notes = resolution;
    if (status === "rejected") {
      if (!rejection.trim()) {
        setToast({ kind: "err", msg: "A rejection reason is required" });
        return;
      }
      patch.rejection_reason = rejection;
    }
    update(patch);
  };

  const addComment = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api(`/tasks/${id}/comments`, { method: "POST", body: JSON.stringify({ body: comment }) });
      setComment("");
      load();
    } catch (e: any) {
      setToast({ kind: "err", msg: e.message });
    }
  };

  if (err) return <ErrorBox message={err} onRetry={load} />;
  if (!task) return <Spinner label="Loading task…" />;
  const canWrite = ["owner", "admin", "plant_manager", "maintenance_engineer"].includes(me?.role ?? "");

  return (
    <div>
      <Link href="/maintenance" className="mb-3 inline-flex items-center gap-1 text-xs text-slate-orbit hover:text-warm"><ArrowLeft size={13} /> Task centre</Link>
      <PageHeader
        title={`${task.ref} · ${task.title}`}
        subtitle={<span className="flex flex-wrap items-center gap-2"><StatusBadge status={task.status} /><StatusBadge status={task.priority} /> <span>· {task.asset?.name}</span> {task.due_date && <span>· due {fmt.date(task.due_date)}</span>}</span>}
      />
      <div className="grid gap-4 lg:grid-cols-[1.5fr_1fr]">
        <div className="space-y-4">
          <Section title="Workflow">
            <div className="flex flex-wrap gap-2">
              {(task.allowed_transitions ?? []).length === 0 && <p className="text-xs text-slate-orbit">This task is in a terminal state.</p>}
              {(task.allowed_transitions ?? []).map((s: string) => (
                <button key={s} className={s === "rejected" ? "btn-danger !py-1 !text-xs" : s === "resolved" || s === "closed" ? "btn-lime !py-1 !text-xs" : "btn !py-1 !text-xs"} disabled={!canWrite} onClick={() => transition(s)}>
                  {STATUS_LABEL[s] ?? s}
                </button>
              ))}
            </div>
            {(task.allowed_transitions ?? []).includes("resolved") && (
              <label className="mt-3 block"><span className="label mb-1 block">Resolution notes (attached when resolving)</span>
                <textarea className="input min-h-[64px]" value={resolution} onChange={(e) => setResolution(e.target.value)} placeholder="What was done, parts used, readings after repair…" />
              </label>
            )}
            {(task.allowed_transitions ?? []).includes("rejected") && (
              <label className="mt-3 block"><span className="label mb-1 block">Rejection reason (required)</span>
                <input className="input" value={rejection} onChange={(e) => setRejection(e.target.value)} placeholder="e.g. Duplicate of MT-00003" />
              </label>
            )}
            <div className="mt-4 grid gap-3 md:grid-cols-2">
              <label className="block"><span className="label mb-1 block">Assignee</span>
                <select className="select" value={task.assignee?.id ?? ""} disabled={!canWrite} onChange={(e) => update({ assignee_id: e.target.value || null })}>
                  <option value="">Unassigned</option>
                  {members.map((m) => <option key={m.id} value={m.id}>{m.full_name}</option>)}
                </select>
              </label>
              <label className="block"><span className="label mb-1 block">Priority</span>
                <select className="select" value={task.priority} disabled={!canWrite} onChange={(e) => update({ priority: e.target.value })}>
                  {["low", "medium", "high", "critical"].map((p) => <option key={p}>{p}</option>)}
                </select>
              </label>
            </div>
          </Section>

          <Section title="Comments">
            <form onSubmit={addComment} className="mb-3 flex gap-2">
              <input className="input" value={comment} onChange={(e) => setComment(e.target.value)} placeholder="Add a note for the team…" />
              <button className="btn-primary" disabled={!comment.trim() || !canWrite}>Post</button>
            </form>
            {task.comments.length === 0 ? <p className="text-xs text-slate-orbit">No comments yet.</p> : (
              <ul className="space-y-2">
                {task.comments.map((c: any) => (
                  <li key={c.id} className="rounded border border-edge/50 p-2.5">
                    <div className="flex justify-between text-[11px] text-slate-orbit"><span className="font-medium text-warm">{c.author}</span><span>{fmt.datetime(c.at)}</span></div>
                    <p className="mt-1 text-[12.5px] text-warm/85">{c.body}</p>
                  </li>
                ))}
              </ul>
            )}
          </Section>
        </div>

        <div className="space-y-4">
          <Section title="Details">
            <dl className="space-y-1.5 text-[12px]">
              {[
                ["Description", task.description], ["Machine", task.asset?.name], ["Created by", task.created_by],
                ["Created", fmt.datetime(task.created_at)], ["Acknowledged", fmt.datetime(task.acknowledged_at)],
                ["Completed", fmt.datetime(task.completed_at)], ["Resolution", task.resolution_notes],
                ["Rejection reason", task.rejection_reason],
              ].map(([k, v]) => (
                <div key={k as string}><dt className="text-[10px] uppercase tracking-wider text-slate-orbit">{k}</dt><dd className="text-warm">{v || "—"}</dd></div>
              ))}
            </dl>
            <div className="mt-3 flex flex-wrap gap-2">
              {task.anomaly_id && <Link href={`/anomalies`} className="btn !py-1 !text-[11px]">View source anomaly</Link>}
              {task.inspection_id && <Link href={`/vision/${task.inspection_id}`} className="btn !py-1 !text-[11px]">View source inspection</Link>}
            </div>
          </Section>
          <Section title="Audit trail">
            {task.audit.length === 0 ? <p className="text-xs text-slate-orbit">No changes recorded yet.</p> : (
              <ul className="space-y-1.5 text-[11.5px]">
                {task.audit.map((a: any, i: number) => (
                  <li key={i} className="flex justify-between gap-2 text-slate-orbit"><span className="text-warm">{a.action}</span><span>{fmt.datetime(a.at)}</span></li>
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
