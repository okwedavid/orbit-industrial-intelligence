"use client";

import { ArrowRight, Loader2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Logo } from "@/components/Logo";
import { useAuth } from "@/lib/auth";

export default function LoginPage() {
  const { login } = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await login(email.trim(), password);
      router.push("/");
    } catch (err: any) {
      setError(err.message || "Sign-in failed");
    } finally {
      setBusy(false);
    }
  };

  const useDemo = () => {
    setEmail("demo@orbit.industrial");
    setPassword("OrbitDemo!2026");
  };

  return (
    <div className="grid min-h-screen lg:grid-cols-[1.1fr_1fr]">
      <div className="relative hidden flex-col justify-between overflow-hidden border-r border-edge/60 bg-panel2 p-10 lg:flex">
        <div className="grid-bg absolute inset-0 opacity-50" aria-hidden />
        <div className="relative">
          <Logo size={30} />
        </div>
        <div className="relative max-w-md">
          <h1 className="text-2xl font-semibold leading-tight text-warm">
            See problems earlier.
            <br />
            Understand your machines.
            <br />
            <span className="text-teal">Keep production moving.</span>
          </h1>
          <p className="mt-4 text-sm leading-relaxed text-slate-orbit">
            ORBIT combines computer-vision inspection, equipment health analytics, maintenance
            knowledge and workflow in one operational platform — every AI output traceable to its evidence.
          </p>
          <div className="mt-8 grid grid-cols-2 gap-3 text-[12px] text-slate-orbit">
            {["Vision inspection with evidence", "Per-asset anomaly baselines", "Grounded maintenance assistant", "Digital factory twin"].map((t) => (
              <div key={t} className="flex items-center gap-2">
                <span className="status-dot bg-teal" /> {t}
              </div>
            ))}
          </div>
        </div>
        <p className="relative text-[11px] text-slate-orbit/70">
          ORBIT is an advisory platform. It never controls machinery and does not replace certified safety systems.
        </p>
      </div>

      <div className="flex items-center justify-center p-6">
        <div className="w-full max-w-sm">
          <div className="mb-8 lg:hidden">
            <Logo size={28} />
          </div>
          <h2 className="text-lg font-semibold text-warm">Sign in</h2>
          <p className="mt-1 text-sm text-slate-orbit">Continue to your plant workspace.</p>
          <form onSubmit={submit} className="mt-6 space-y-4">
            <label className="block">
              <span className="label mb-1 block">Email</span>
              <input className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" placeholder="you@company.com" />
            </label>
            <label className="block">
              <span className="label mb-1 block">Password</span>
              <input className="input" type="password" required value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" placeholder="••••••••••" />
            </label>
            {error && <div className="rounded border border-coral/40 bg-coral/10 p-2 text-xs text-coral">{error}</div>}
            <button className="btn-primary w-full !py-2" disabled={busy}>
              {busy ? <Loader2 size={15} className="animate-spin" /> : <ArrowRight size={15} />}
              {busy ? "Signing in…" : "Sign in"}
            </button>
          </form>
          <button onClick={useDemo} className="mt-3 w-full rounded border border-amber/30 bg-amber/5 px-3 py-2 text-left text-[11px] leading-snug text-amber hover:bg-amber/10">
            <span className="font-semibold">Use demonstration account</span>
            <br />
            demo@orbit.industrial · OrbitDemo!2026 — pre-filled sample facility, simulated telemetry, clearly labelled DEMO.
          </button>
          <p className="mt-6 text-center text-xs text-slate-orbit">
            New to ORBIT?{" "}
            <Link href="/register" className="link">
              Create an organisation
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
