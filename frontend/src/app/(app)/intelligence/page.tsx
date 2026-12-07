"use client";

import { BookOpen, Brain, FileText, Send, ThumbsDown, ThumbsUp, Upload } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api, fmt } from "@/lib/api";
import { Empty, ErrorBox, PageHeader, Section, Spinner, StatusBadge, Toast } from "@/lib/ui";

type Msg = { role: "user" | "assistant"; content: string; citations?: any[]; ops?: any[]; meta?: any };

export default function IntelligencePage() {
  const [docs, setDocs] = useState<any[]>([]);
  const [messages, setMessages] = useState<Msg[]>([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [title, setTitle] = useState("");
  const [uploading, setUploading] = useState(false);
  const [assets, setAssets] = useState<any[]>([]);
  const [assetId, setAssetId] = useState("");
  const [toast, setToast] = useState<{ kind: "ok" | "err"; msg: string } | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const endRef = useRef<HTMLDivElement>(null);

  const loadDocs = () => api<any>("/documents?page_size=50").then((r) => setDocs(r.items)).catch((e) => setErr(e.message));
  useEffect(() => {
    loadDocs();
    api<any>("/assistant/suggestions").then((r) => setSuggestions(r.suggestions)).catch(() => {});
    api<any>("/assets?page_size=200").then((r) => setAssets(r.items)).catch(() => {});
  }, []);
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [messages, busy]);

  const ask = async (q?: string) => {
    const text = (q ?? question).trim();
    if (!text || busy) return;
    setMessages((m) => [...m, { role: "user", content: text }]);
    setQuestion("");
    setBusy(true);
    setErr(null);
    try {
      const res = await api<any>("/assistant/ask", { method: "POST", body: JSON.stringify({ question: text, asset_id: assetId || null }) });
      setMessages((m) => [...m, { role: "assistant", content: res.answer, citations: res.citations, ops: res.ops_facts, meta: res }]);
    } catch (e: any) {
      setErr(e.message);
      setMessages((m) => [...m, { role: "assistant", content: `Request failed: ${e.message}` }]);
    } finally {
      setBusy(false);
    }
  };

  const upload = async (file: File) => {
    if (!title.trim()) {
      setToast({ kind: "err", msg: "Give the document a title first." });
      return;
    }
    setUploading(true);
    const fd = new FormData();
    fd.append("file", file);
    fd.append("title", title);
    try {
      const d = await api<any>("/documents", { method: "POST", body: fd });
      setToast({ kind: d.status === "indexed" ? "ok" : "err", msg: d.status === "indexed" ? `Indexed "${d.title}"` : `Indexing failed: ${d.indexing_error}` });
      setTitle("");
      loadDocs();
    } catch (e: any) {
      setToast({ kind: "err", msg: e.message });
    } finally {
      setUploading(false);
    }
  };

  const feedback = async (m: Msg, rating: number) => {
    const lastUser = [...messages].reverse().find((x) => x.role === "user");
    await api("/assistant/feedback", { method: "POST", body: JSON.stringify({ question: lastUser?.content ?? "", answer: m.content, citations: m.citations ?? [], rating, mode: m.meta?.mode }) }).catch(() => {});
    setToast({ kind: "ok", msg: "Feedback recorded" });
  };

  return (
    <div>
      <PageHeader
        title="ORBIT Intelligence"
        subtitle="Grounded maintenance assistant. Answers cite the document, page and passage they came from; when evidence is insufficient it says so rather than inventing specifications."
      />
      {err && <div className="mb-3"><ErrorBox message={err} /></div>}
      <div className="grid gap-4 xl:grid-cols-[1fr_340px]">
        <div className="card flex min-h-[560px] flex-col">
          <div className="flex-1 space-y-4 overflow-y-auto p-4">
            {messages.length === 0 && (
              <div className="py-8">
                <Empty
                  icon={<Brain size={24} />}
                  title="Ask about equipment, procedures or records"
                  hint="The assistant retrieves from documents uploaded for this organisation and reads this workspace's inspections, anomalies and tasks. It never invents specs."
                />
                <div className="mx-auto mt-4 flex max-w-xl flex-col gap-2">
                  {suggestions.map((s) => (
                    <button key={s} onClick={() => ask(s)} className="rounded-md border border-edge bg-charcoal px-3 py-2 text-left text-[12.5px] text-warm hover:border-teal/50">
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {messages.map((m, i) => (
              <div key={i} className={m.role === "user" ? "flex justify-end" : ""}>
                <div className={m.role === "user" ? "max-w-[80%] rounded-lg bg-teal/15 px-3 py-2 text-[13px] text-warm" : "max-w-full"}>
                  {m.role === "user" ? m.content : <AssistantMessage msg={m} onFeedback={feedback} />}
                </div>
              </div>
            ))}
            {busy && <div className="flex items-center gap-2 text-xs text-slate-orbit"><Spinner label="Retrieving and grounding…" /></div>}
            <div ref={endRef} />
          </div>
          <div className="border-t border-edge/60 p-3">
            <div className="mb-2 flex items-center gap-2">
              <select className="select !w-auto !py-1 !text-xs" value={assetId} onChange={(e) => setAssetId(e.target.value)} aria-label="Filter by machine">
                <option value="">All machines</option>
                {assets.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
              </select>
              <span className="text-[10.5px] text-slate-orbit">Restrict document answers to this machine where possible.</span>
            </div>
            <form onSubmit={(e) => { e.preventDefault(); ask(); }} className="flex gap-2">
              <input className="input" value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="Ask about a machine, procedure or recent finding…" aria-label="Question" />
              <button className="btn-primary" disabled={busy || !question.trim()}><Send size={14} /> Ask</button>
            </form>
          </div>
        </div>

        <div className="space-y-4">
          <Section title="Knowledge library" right={<span className="text-[11px] text-slate-orbit">{docs.filter((d) => d.status === "indexed").length} indexed</span>}>
            <div className="mb-3 space-y-2">
              <input className="input !py-1.5" placeholder="Document title" value={title} onChange={(e) => setTitle(e.target.value)} />
              <button className="btn-primary w-full !py-1.5" disabled={uploading || !title.trim()} onClick={() => fileRef.current?.click()}>
                <Upload size={13} /> {uploading ? "Indexing…" : "Upload PDF / TXT / MD"}
              </button>
              <input ref={fileRef} type="file" accept=".pdf,.txt,.md,.csv" className="hidden" onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} />
            </div>
            {docs.length === 0 ? (
              <p className="text-xs text-slate-orbit">No documents yet. Upload approved manuals or procedures so the assistant can cite them.</p>
            ) : (
              <ul className="divide-y divide-edge/40">
                {docs.map((d) => (
                  <li key={d.id} className="py-2">
                    <div className="flex items-start gap-2">
                      <FileText size={14} className="mt-0.5 shrink-0 text-slate-orbit" />
                      <div className="min-w-0 flex-1">
                        <div className="truncate text-[12px] font-medium text-warm">{d.title}</div>
                        <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[10px] text-slate-orbit">
                          <StatusBadge status={d.status === "indexed" ? "operational" : "fail"} label={d.status} />
                          {d.pages && <span>{d.pages}p</span>}
                          {d.ocr_used && <span>OCR</span>}
                          {d.is_demo && <span className="demo-chip !px-1 !text-[9px]">DEMO</span>}
                        </div>
                        {d.indexing_error && <div className="mt-1 text-[10px] text-coral">{d.indexing_error}</div>}
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Section>
          <div className="card card-pad text-[11px] leading-relaxed text-slate-orbit">
            <div className="mb-1 flex items-center gap-1.5 text-[11px] font-medium text-warm"><BookOpen size={12} /> How grounding works</div>
            Answers are assembled only from retrieved passages and workspace records. Each passage is cited with its document and page. If no passage clears the similarity floor, the assistant refuses. The default provider is a deterministic extractive reader (no external LLM); an OpenAI provider can be configured server-side with a strict citation-only prompt.
          </div>
        </div>
      </div>
      {toast && <Toast kind={toast.kind} message={toast.msg} onClose={() => setToast(null)} />}
    </div>
  );
}

function AssistantMessage({ msg, onFeedback }: { msg: Msg; onFeedback: (m: Msg, rating: number) => void }) {
  return (
    <div className="rounded-lg border border-edge/60 bg-panel2/70 p-3">
      <div className="whitespace-pre-wrap text-[13px] leading-relaxed text-warm">{msg.content}</div>
      {msg.citations && msg.citations.length > 0 && (
        <div className="mt-3 border-t border-edge/50 pt-2">
          <div className="label mb-1.5">Sources</div>
          <ol className="space-y-1.5">
            {msg.citations.map((c) => (
              <li key={c.n} className="text-[11px] text-slate-orbit">
                <span className="num text-teal">[{c.n}]</span>{" "}
                <span className="font-medium text-warm">{c.document_title}</span>
                {c.page ? ` · p.${c.page}` : ""} <span className="opacity-60">· similarity {c.similarity?.toFixed?.(2)}</span>
                <div className="mt-0.5 line-clamp-2 opacity-80">{c.excerpt}</div>
              </li>
            ))}
          </ol>
        </div>
      )}
      {msg.meta && (
        <div className="mt-2 flex flex-wrap items-center gap-2 text-[10px] text-slate-orbit">
          <span>mode: {msg.meta.mode}</span>
          <span>· best similarity {msg.meta.best_similarity}</span>
          <span>· {msg.meta.evidence_sufficient ? "evidence found" : "insufficient evidence"}</span>
          <span className="ml-auto flex gap-1">
            <button onClick={() => onFeedback(msg, 1)} className="rounded p-1 hover:bg-white/10" aria-label="Helpful"><ThumbsUp size={12} /></button>
            <button onClick={() => onFeedback(msg, -1)} className="rounded p-1 hover:bg-white/10" aria-label="Not helpful"><ThumbsDown size={12} /></button>
          </span>
        </div>
      )}
      {msg.meta?.limitations && <p className="mt-1 text-[10px] italic text-slate-orbit/80">{msg.meta.limitations}</p>}
    </div>
  );
}
