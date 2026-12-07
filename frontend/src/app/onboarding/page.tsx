"use client";

import { ArrowRight, Check, Factory, Plus } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { Logo } from "@/components/Logo";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";

const STEPS = [
  { id: 1, title: "Create a facility", body: "A facility groups production lines and machines — e.g. a plant or workshop." },
  { id: 2, title: "Add a production line", body: "Lines organise machines into the way your plant actually runs." },
  { id: 3, title: "Register your first machine", body: "Machines carry sensors, inspections, anomalies and maintenance history." },
];

export default function OnboardingPage() {
  const { refresh } = useAuth();
  const router = useRouter();
  const [facility, setFacility] = useState({ name: "", code: "" });
  const [line, setLine] = useState({ name: "", code: "" });
  const [machine, setMachine] = useState({ name: "", asset_tag: "", category: "Pump", manufacturer: "", model: "" });
  const [state, setState] = useState({ facilityId: "", lineId: "", machineDone: false });
  const [msg, setMsg] = useState<string | null>(null);

  const createFacility = async (e: React.FormEvent) => {
    e.preventDefault();
    const f = await api<any>("/facilities", { method: "POST", body: JSON.stringify(facility) });
    setState((s) => ({ ...s, facilityId: f.id }));
    setMsg(`Facility "${f.name}" created.`);
  };
  const createLine = async (e: React.FormEvent) => {
    e.preventDefault();
    const l = await api<any>("/production-lines", { method: "POST", body: JSON.stringify({ ...line, facility_id: state.facilityId }) });
    setState((s) => ({ ...s, lineId: l.id }));
    setMsg(`Line "${l.name}" created.`);
  };
  const createMachine = async (e: React.FormEvent) => {
    e.preventDefault();
    await api("/assets", {
      method: "POST",
      body: JSON.stringify({ ...machine, facility_id: state.facilityId, production_line_id: state.lineId || null }),
    });
    setState((s) => ({ ...s, machineDone: true }));
    setMsg("Machine registered. You're ready to explore ORBIT.");
  };

  return (
    <div className="mx-auto max-w-2xl p-6">
      <div className="mb-8 flex items-center gap-3">
        <Logo size={26} />
        <span className="text-[12px] uppercase tracking-[0.2em] text-slate-orbit">Setup</span>
      </div>
      <h1 className="text-xl font-semibold text-warm">Set up your first plant</h1>
      <p className="mt-1 text-sm text-slate-orbit">Three steps. You can change everything later in Administration.</p>
      {msg && <div className="mt-4 rounded border border-teal/40 bg-teal/10 p-2 text-xs text-teal">{msg}</div>}

      <div className="mt-6 space-y-4">
        <Step n={1} title={STEPS[0].title} body={STEPS[0].body} done={!!state.facilityId}>
          {state.facilityId ? (
            <Done text={`Facility created (${state.facilityId.slice(0, 8)}…)`} />
          ) : (
            <form onSubmit={createFacility} className="grid gap-2 sm:grid-cols-[1fr_140px_auto]">
              <input className="input" required placeholder="Plant name" value={facility.name} onChange={(e) => setFacility({ ...facility, name: e.target.value })} />
              <input className="input" required placeholder="Code e.g. PHC-01" value={facility.code} onChange={(e) => setFacility({ ...facility, code: e.target.value })} />
              <button className="btn-primary"><Plus size={14} /> Create</button>
            </form>
          )}
        </Step>
        <Step n={2} title={STEPS[1].title} body={STEPS[1].body} done={!!state.lineId} disabled={!state.facilityId}>
          {state.lineId ? (
            <Done text="Production line created" />
          ) : (
            <form onSubmit={createLine} className="grid gap-2 sm:grid-cols-[1fr_140px_auto]">
              <input className="input" required disabled={!state.facilityId} placeholder="Line name" value={line.name} onChange={(e) => setLine({ ...line, name: e.target.value })} />
              <input className="input" required disabled={!state.facilityId} placeholder="Code e.g. LINE-A" value={line.code} onChange={(e) => setLine({ ...line, code: e.target.value })} />
              <button className="btn-primary" disabled={!state.facilityId}><Plus size={14} /> Create</button>
            </form>
          )}
        </Step>
        <Step n={3} title={STEPS[2].title} body={STEPS[2].body} done={state.machineDone} disabled={!state.facilityId}>
          {state.machineDone ? (
            <Done text="Machine registered" />
          ) : (
            <form onSubmit={createMachine} className="grid gap-2 sm:grid-cols-2">
              <input className="input" required disabled={!state.facilityId} placeholder="Machine name" value={machine.name} onChange={(e) => setMachine({ ...machine, name: e.target.value })} />
              <input className="input" required disabled={!state.facilityId} placeholder="Asset tag e.g. PMP-001" value={machine.asset_tag} onChange={(e) => setMachine({ ...machine, asset_tag: e.target.value })} />
              <select className="select" disabled={!state.facilityId} value={machine.category} onChange={(e) => setMachine({ ...machine, category: e.target.value })}>
                {["Pump", "Motor", "Compressor", "Conveyor", "CNC Equipment", "Industrial Fan", "Hydraulic Equipment", "Bearings", "Other"].map((c) => (
                  <option key={c}>{c}</option>
                ))}
              </select>
              <input className="input" disabled={!state.facilityId} placeholder="Manufacturer (optional)" value={machine.manufacturer} onChange={(e) => setMachine({ ...machine, manufacturer: e.target.value })} />
              <button className="btn-primary sm:col-span-2" disabled={!state.facilityId}><Plus size={14} /> Register machine</button>
            </form>
          )}
        </Step>
      </div>

      <div className="mt-8 flex items-center justify-between">
        <button className="btn" onClick={() => router.push("/")}>Skip for now</button>
        <button className="btn-primary" onClick={() => router.push("/")}>
          Go to dashboard <ArrowRight size={14} />
        </button>
      </div>
    </div>
  );
}

function Step({ n, title, body, children, done, disabled }: { n: number; title: string; body: string; children: React.ReactNode; done?: boolean; disabled?: boolean }) {
  return (
    <div className={`card card-pad ${disabled ? "opacity-50" : ""}`}>
      <div className="flex items-start gap-3">
        <div className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[11px] font-bold ${done ? "bg-teal text-graphite" : "bg-charcoal text-slate-orbit border border-edge"}`}>
          {done ? <Check size={13} /> : n}
        </div>
        <div className="min-w-0 flex-1">
          <div className="text-sm font-semibold text-warm">{title}</div>
          <div className="mb-3 mt-0.5 text-[12px] text-slate-orbit">{body}</div>
          {children}
        </div>
      </div>
    </div>
  );
}

function Done({ text }: { text: string }) {
  return (
    <div className="flex items-center gap-1.5 text-xs text-teal">
      <Check size={13} /> {text}
    </div>
  );
}
