"use client";

import { Download, FileBarChart2, FileText } from "lucide-react";
import { useEffect, useState } from "react";
import { api, downloadFile, fmt } from "@/lib/api";
import { Empty, ErrorBox, PageHeader, Section, Spinner, Toast } from "@/lib/ui";

export default function ReportsPage() {
  const [kinds, setKinds] = useState<any[]>([]);
  const [history, setHistory] = useState<any[]>([]);
  const [kind, setKind] = useState("machine_health");
  const [days, setDays] = useState(30);
  const [format, setFormat] = useState("pdf");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [toast, setToast] = useState<{ kind: "ok" | "err"; msg: string } | null>(null);

  const load = () => api<any[]>("/reports").then(setHistory).catch((e) => setErr(e.message));
  useEffect(() => {
    api<any[]>("/reports/kinds").then(setKinds).catch((e) => setErr(e.message));
    load();
  }, []);

  const generate = async () => {
    setBusy(true);
    setErr(null);
    try {
      const r = await api<any>("/reports", { method: "POST", body: JSON.stringify({ kind, days, format }) });
      setToast({ kind: "ok", msg: `Generated ${r.filename}` });
      await load();
      await downloadFile(r.download_url, r.filename);
    } catch (e: any) {
      setToast({ kind: "err", msg: e.message });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div>
      <PageHeader title="Reports" subtitle="Downloadable PDF and CSV reports generated from live records — asset health, inspection findings, anomaly events, maintenance history and facility reliability. Every report states its reporting period, data sources and limitations." />
      {err && <ErrorBox message={err} onRetry={load} />}
      <div className="grid gap-4 lg:grid-cols-[380px_1fr]">
        <Section title="Generate a report">
          <div className="space-y-3">
            <label className="block"><span className="label mb-1 block">Report type</span>
              <select className="select" value={kind} onChange={(e) => setKind(e.target.value)}>
                {kinds.map((k) => <option key={k.kind} value={k.kind}>{k.label}</option>)}
              </select>
            </label>
            <label className="block"><span className="label mb-1 block">Reporting period</span>
              <select className="select" value={days} onChange={(e) => setDays(Number(e.target.value))}>
                {[7, 30, 90, 180, 365].map((d) => <option key={d} value={d}>Last {d} days</option>)}
              </select>
            </label>
            <label className="block"><span className="label mb-1 block">Format</span>
              <select className="select" value={format} onChange={(e) => setFormat(e.target.value)}>
                <option value="pdf">PDF</option>
                <option value="csv">CSV</option>
              </select>
            </label>
            <button className="btn-primary w-full" onClick={generate} disabled={busy}>
              <FileBarChart2 size={14} /> {busy ? "Generating…" : "Generate & download"}
            </button>
          </div>
        </Section>
        <Section title="Report history" right={<span className="text-[11px] text-slate-orbit">{history.length} reports</span>}>
          {err && <ErrorBox message={err} />}
          {history.length === 0 ? (
            <Empty icon={<FileText size={22} />} title="No reports yet" hint="Generate your first report — it will be built from the records currently in this workspace." />
          ) : (
            <ul className="divide-y divide-edge/40">
              {history.map((r) => (
                <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                  <div className="flex items-center gap-2">
                    <FileText size={14} className="text-slate-orbit" />
                    <span className="text-[12.5px] text-warm">{kinds.find((k) => k.kind === r.kind)?.label ?? r.kind}</span>
                    <span className="badge border border-edge bg-white/5 text-slate-orbit">{r.format.toUpperCase()}</span>
                    {r.params?.days && <span className="text-[11px] text-slate-orbit">{r.params.days}d</span>}
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="text-[11px] text-slate-orbit">{fmt.datetime(r.created_at)}</span>
                    <button className="btn !py-1 !text-[11px]" onClick={() => downloadFile(r.download_url, `orbit-${r.kind}.${r.format}`).catch((e) => setToast({ kind: "err", msg: e.message }))}>
                      <Download size={12} /> Download
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Section>
      </div>
      {toast && <Toast kind={toast.kind} message={toast.msg} onClose={() => setToast(null)} />}
    </div>
  );
}
