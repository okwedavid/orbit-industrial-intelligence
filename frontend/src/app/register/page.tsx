"use client";

import { ArrowRight, Loader2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Logo } from "@/components/Logo";
import { useAuth } from "@/lib/auth";

export default function RegisterPage() {
  const { register } = useAuth();
  const router = useRouter();
  const [form, setForm] = useState({ full_name: "", email: "", password: "", organisation_name: "", industry: "" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (form.password.length < 10) {
      setError("Password must be at least 10 characters.");
      return;
    }
    setBusy(true);
    try {
      await register({ ...form, email: form.email.trim(), industry: form.industry || undefined });
      router.push("/onboarding");
    } catch (err: any) {
      setError(err.message || "Registration failed");
    } finally {
      setBusy(false);
    }
  };

  const set = (k: string) => (e: React.ChangeEvent<HTMLInputElement>) => setForm((f) => ({ ...f, [k]: e.target.value }));

  return (
    <div className="flex min-h-screen items-center justify-center p-6">
      <div className="w-full max-w-md">
        <div className="mb-8">
          <Logo size={28} />
        </div>
        <h1 className="text-lg font-semibold text-warm">Create your organisation</h1>
        <p className="mt-1 text-sm text-slate-orbit">
          You will be the owner of a new workspace. Facilities, machines and users are isolated to your organisation.
        </p>
        <form onSubmit={submit} className="mt-6 space-y-3.5">
          <div className="grid gap-3.5 sm:grid-cols-2">
            <label className="block">
              <span className="label mb-1 block">Full name</span>
              <input className="input" required value={form.full_name} onChange={set("full_name")} placeholder="Amara Obi" />
            </label>
            <label className="block">
              <span className="label mb-1 block">Organisation</span>
              <input className="input" required value={form.organisation_name} onChange={set("organisation_name")} placeholder="Acme Manufacturing Ltd" />
            </label>
          </div>
          <label className="block">
            <span className="label mb-1 block">Work email</span>
            <input className="input" type="email" required value={form.email} onChange={set("email")} placeholder="you@company.com" />
          </label>
          <label className="block">
            <span className="label mb-1 block">Password</span>
            <input className="input" type="password" required minLength={10} value={form.password} onChange={set("password")} placeholder="At least 10 characters" />
          </label>
          <label className="block">
            <span className="label mb-1 block">Industry (optional)</span>
            <input className="input" value={form.industry} onChange={set("industry")} placeholder="Metal fabrication, packaging, FMCG…" />
          </label>
          {error && <div className="rounded border border-coral/40 bg-coral/10 p-2 text-xs text-coral">{error}</div>}
          <button className="btn-primary w-full !py-2" disabled={busy}>
            {busy ? <Loader2 size={15} className="animate-spin" /> : <ArrowRight size={15} />}
            {busy ? "Creating…" : "Create organisation"}
          </button>
        </form>
        <p className="mt-6 text-center text-xs text-slate-orbit">
          Already have an account?{" "}
          <Link href="/login" className="link">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
