"use client";

import { Plus, Shield, Users } from "lucide-react";
import { useEffect, useState } from "react";
import { api, fmt } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { ErrorBox, PageHeader, Section, Spinner, StatusBadge, Tabs, Toast } from "@/lib/ui";

const ROLES = ["owner", "admin", "plant_manager", "maintenance_engineer", "quality_inspector", "analyst"];

const ADMIN_CAPS: Record<string, string[]> = {
  owner: ["*"],
  admin: ["*"],
  plant_manager: ["org:read", "audit:read", "admin:read"],
  maintenance_engineer: ["org:read"],
  quality_inspector: ["org:read"],
  analyst: ["org:read"],
};
function can(role: string | undefined, cap: string) {
  const caps = ADMIN_CAPS[role ?? ""] ?? [];
  return caps.includes("*") || caps.includes(cap);
}

export default function AdminPage() {
  const { me, activeOrg } = useAuth();
  const [tab, setTab] = useState("organisation");
  const [org, setOrg] = useState<any>(null);
  const [members, setMembers] = useState<any[]>([]);
  const [audit, setAudit] = useState<any>(null);
  const [sources, setSources] = useState<any[]>([]);
  const [models, setModels] = useState<any[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [toast, setToast] = useState<{ kind: "ok" | "err"; msg: string } | null>(null);
  const [invite, setInvite] = useState({ email: "", full_name: "", password: "", role: "maintenance_engineer" });

  const load = () => {
    setErr(null);
    api("/admin/organisation").then(setOrg).catch((e) => setErr(e.message));
    api<any[]>("/admin/members").then(setMembers).catch(() => {});
    api("/admin/audit-logs?page_size=30").then(setAudit).catch(() => {});
    api<any[]>("/admin/data-sources").then(setSources).catch(() => {});
    api<any[]>("/models").then(setModels).catch(() => {});
  };
  useEffect(load, []);

  const addMember = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api("/admin/members", { method: "POST", body: JSON.stringify(invite) });
      setToast({ kind: "ok", msg: "Member added" });
      setInvite({ email: "", full_name: "", password: "", role: "maintenance_engineer" });
      load();
    } catch (e: any) {
      setToast({ kind: "err", msg: e.message });
    }
  };

  const changeRole = async (id: string, role: string) => {
    try {
      await api(`/admin/members/${id}?role=${role}`, { method: "PATCH" });
      setToast({ kind: "ok", msg: "Role updated" });
      load();
    } catch (e: any) {
      setToast({ kind: "err", msg: e.message });
    }
  };

  if (err) return <ErrorBox message={err} onRetry={load} />;
  if (!org) return <Spinner label="Loading administration…" />;

  return (
    <div>
      <PageHeader title="Administration" subtitle={`Organisation: ${org.name} · ${org.members} members · your role: ${me?.role.replace(/_/g, " ")}`} />
      <Tabs
        tabs={[
          { id: "organisation", label: "Organisation" },
          ...(can(me?.role, "admin:read") ? [{ id: "members", label: "Members & roles", count: members.length }] : []),
          { id: "sources", label: "Data sources" },
          { id: "models", label: "Model registry", count: models.length },
          ...(can(me?.role, "audit:read") ? [{ id: "audit", label: "Audit log" }] : []),
        ]}
        active={tab}
        onChange={setTab}
      />
      <div className="mt-4 space-y-4">
        {tab === "organisation" && (
          <div className="grid gap-4 md:grid-cols-2">
            <Section title="Profile">
              <dl className="space-y-2 text-[13px]">
                <Row k="Name" v={org.name} /><Row k="Slug" v={org.slug} /><Row k="Industry" v={org.industry} /><Row k="Country" v={org.country} /><Row k="Demo organisation" v={org.is_demo ? "yes" : "no"} />
              </dl>
            </Section>
            <Section title="Feature availability">
              <dl className="space-y-2 text-[13px]">
                <Row k="Vision" v={org.features?.vision ? "enabled" : "off"} />
                <Row k="Predict" v={org.features?.predict ? "enabled" : "off"} />
                <Row k="Assistant provider" v={org.features?.assistant_provider} />
                <Row k="Demo mode flag" v={org.features?.demo_mode ? "on" : "off"} />
              </dl>
              <p className="mt-3 text-[11px] leading-relaxed text-slate-orbit">
                Per-role permissions are enforced on the backend for every mutating endpoint (see docs/security.md). Frontend navigation hides controls you cannot use, but the API is the source of truth.
              </p>
            </Section>
          </div>
        )}

        {tab === "members" && (
          <div className="grid gap-4 lg:grid-cols-[1fr_360px]">
            <Section title="Members">
              <table className="w-full">
                <thead><tr><th className="th">Name</th><th className="th">Email</th><th className="th">Role</th><th className="th">Last login</th></tr></thead>
                <tbody className="divide-y divide-edge/40">
                  {members.map((m) => (
                    <tr key={m.id}>
                      <td className="td">{m.full_name}</td>
                      <td className="td text-slate-orbit">{m.email}</td>
                      <td className="td">
                        <select className="select !w-auto !py-1 !text-xs" value={m.role} disabled={!["owner", "admin"].includes(me?.role ?? "")} onChange={(e) => changeRole(m.id, e.target.value)} aria-label={`Role for ${m.full_name}`}>
                          {ROLES.map((r) => <option key={r} value={r}>{r.replace(/_/g, " ")}</option>)}
                        </select>
                      </td>
                      <td className="td text-slate-orbit">{fmt.datetime(m.last_login_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Section>
            <Section title="Add member">
              <form onSubmit={addMember} className="space-y-2">
                <input className="input" required placeholder="Full name" value={invite.full_name} onChange={(e) => setInvite({ ...invite, full_name: e.target.value })} />
                <input className="input" required type="email" placeholder="Email" value={invite.email} onChange={(e) => setInvite({ ...invite, email: e.target.value })} />
                <input className="input" required minLength={10} placeholder="Temporary password (10+ chars)" value={invite.password} onChange={(e) => setInvite({ ...invite, password: e.target.value })} />
                <select className="select" value={invite.role} onChange={(e) => setInvite({ ...invite, role: e.target.value })}>
                  {ROLES.map((r) => <option key={r} value={r}>{r.replace(/_/g, " ")}</option>)}
                </select>
                <button className="btn-primary w-full"><Users size={14} /> Add member</button>
              </form>
            </Section>
          </div>
        )}

        {tab === "sources" && (
          <Section title="Data sources">
            {sources.length === 0 ? <p className="text-xs text-slate-orbit">No data sources configured.</p> : (
              <ul className="divide-y divide-edge/40">
                {sources.map((s) => (
                  <li key={s.id} className="flex justify-between py-2 text-[13px]">
                    <span className="text-warm">{s.name}</span>
                    <span className="text-slate-orbit">{s.kind} · {s.status} · last seen {fmt.datetime(s.last_seen_at)}</span>
                  </li>
                ))}
              </ul>
            )}
            <p className="mt-3 text-[11px] text-slate-orbit">Telemetry sources include CSV import, the documented ingest API, manual entry and the demonstration simulator. Simulated readings are always tagged at the row level and surfaced in the UI.</p>
          </Section>
        )}

        {tab === "models" && (
          <div className="space-y-3">
            {models.map((m) => (
              <Section key={m.id} title={`${m.key} @ ${m.version}`} right={<StatusBadge status="operational" label={m.status} />}>
                <div className="grid gap-3 text-[12px] md:grid-cols-2">
                  <div className="space-y-1">
                    <Row k="Task" v={m.task.replace(/_/g, " ")} />
                    <Row k="Framework" v={m.framework} />
                    <Row k="Dataset" v={m.provenance?.dataset?.name ?? m.provenance?.datasets?.primary ?? "—"} />
                    <Row k="Licence" v={m.provenance?.dataset?.licence ?? m.provenance?.datasets?.licences ?? "—"} />
                  </div>
                  <div className="space-y-1">
                    {Object.entries(m.metrics ?? {}).slice(0, 6).map(([k, v]: any) => (
                      <Row key={k} k={k.replace(/_/g, " ")} v={typeof v === "object" ? JSON.stringify(v).slice(0, 40) : String(v)} />
                    ))}
                  </div>
                </div>
                <p className="mt-3 border-t border-edge/40 pt-2 text-[11px] leading-relaxed text-slate-orbit">{m.limitations}</p>
              </Section>
            ))}
          </div>
        )}

        {tab === "audit" && (
          <Section title="Audit log">
            {!audit ? <Spinner /> : (
              <table className="w-full">
                <thead><tr><th className="th">When</th><th className="th">Action</th><th className="th">Entity</th><th className="th">Actor</th><th className="th hidden md:table-cell">Meta</th></tr></thead>
                <tbody className="divide-y divide-edge/40">
                  {audit.items.map((a: any) => (
                    <tr key={a.id}>
                      <td className="td text-slate-orbit">{fmt.datetime(a.at)}</td>
                      <td className="td num text-[12px]">{a.action}</td>
                      <td className="td">{a.entity}</td>
                      <td className="td text-slate-orbit">{a.actor}</td>
                      <td className="td hidden md:table-cell text-[11px] text-slate-orbit">{JSON.stringify(a.meta).slice(0, 60)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Section>
        )}
      </div>
      {toast && <Toast kind={toast.kind} message={toast.msg} onClose={() => setToast(null)} />}
    </div>
  );
}

function Row({ k, v }: { k: string; v: any }) {
  return <div className="flex justify-between gap-2"><dt className="capitalize text-slate-orbit">{k}</dt><dd className="text-right text-warm">{v || "—"}</dd></div>;
}
