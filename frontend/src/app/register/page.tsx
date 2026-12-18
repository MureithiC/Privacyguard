"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { PublicShell } from "@/components/public-shell";
import { Alert, Button, DemoCodeNotice, Field } from "@/components/ui";
import { api, errorMessage } from "@/lib/api";
import { COUNTRIES, REGIONS, safeNext } from "@/lib/countries";

function RegisterForm() {
  const router = useRouter();
  const params = useSearchParams();
  const next = safeNext(params.get("next"));
  const [step, setStep] = useState<"form" | "verify">("form");
  const [demoCode, setDemoCode] = useState<string | null>(null);
  const [f, setF] = useState({ email: "", password: "", full_name: "", country: "", region: "", accept_terms: false });
  const [code, setCode] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setF((s) => ({ ...s, [k]: e.target.type === "checkbox" ? (e.target as HTMLInputElement).checked : e.target.value, ...(k === "country" ? { region: "" } : {}) }));

  async function register(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const r = await api("/auth/register", {
        body: { ...f, country: f.country || null, region: f.region && !f.region.endsWith("OTHER") ? f.region : null, full_name: f.full_name || null },
      });
      setDemoCode(r.data.demo_code ?? null);
      setStep("verify");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }

  async function verify(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      await api("/auth/verify-email", { body: { code } });
      router.replace(next);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }

  async function resend() {
    setError(null);
    try {
      const r = await api("/auth/verify-email/request", { body: {} });
      setDemoCode(r.data.demo_code ?? null);
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  if (step === "verify") {
    return (
      <div className="mx-auto max-w-md px-4 py-14 sm:px-6">
        <h1 className="text-2xl font-semibold tracking-tight">Check your email</h1>
        <p className="mt-2 text-sm text-muted">
          We sent a 6-digit code to <strong className="text-ink">{f.email}</strong>. Verifying shows us the address is yours, which unlocks full results and removal requests.
        </p>
        <form onSubmit={verify} className="card mt-6 space-y-4 p-6">
          {demoCode && <DemoCodeNotice code={demoCode} />}
          <Field id="code" label="Verification code">
            <input id="code" inputMode="numeric" autoComplete="one-time-code" pattern="\d{6}" maxLength={6} required autoFocus className="input text-lg tracking-[0.4em]" value={code} onChange={(e) => setCode(e.target.value)} />
          </Field>
          {error && <Alert tone="danger">{error}</Alert>}
          <Button type="submit" className="w-full" loading={loading}>
            Verify email
          </Button>
          <div className="flex justify-between text-sm">
            <button type="button" className="link" onClick={resend}>
              Send a new code
            </button>
            <button type="button" className="text-muted hover:text-ink" onClick={() => router.replace(next)}>
              Do this later
            </button>
          </div>
        </form>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-md px-4 py-14 sm:px-6">
      <h1 className="text-2xl font-semibold tracking-tight">Create your free account</h1>
      <p className="mt-2 text-sm text-muted">An account lets you see full results, send removal requests and get breach alerts.</p>
      <form onSubmit={register} className="card mt-6 space-y-4 p-6">
        <Field id="full_name" label="Full name" hint="Used to find pages about you and to sign your requests.">
          <input id="full_name" autoComplete="name" className="input" value={f.full_name} onChange={set("full_name")} />
        </Field>
        <Field id="email" label="Email">
          <input id="email" type="email" required autoComplete="email" className="input" value={f.email} onChange={set("email")} />
        </Field>
        <Field id="password" label="Password" hint="At least 12 characters. A short phrase works well.">
          <input id="password" type="password" required minLength={12} autoComplete="new-password" className="input" value={f.password} onChange={set("password")} />
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="country" label="Country you live in" hint="Decides which privacy laws protect you.">
            <select id="country" className="input" value={f.country} onChange={set("country")}>
              <option value="">Select…</option>
              {COUNTRIES.map(([c, n]) => (
                <option key={c} value={c}>
                  {n}
                </option>
              ))}
            </select>
          </Field>
          {REGIONS[f.country] && (
            <Field id="region" label="State / province">
              <select id="region" className="input" value={f.region} onChange={set("region")}>
                <option value="">Select…</option>
                {REGIONS[f.country].map(([c, n]) => (
                  <option key={c} value={c}>
                    {n}
                  </option>
                ))}
              </select>
            </Field>
          )}
        </div>
        <label className="flex items-start gap-2 text-sm text-ink-soft">
          <input type="checkbox" required className="mt-1 h-4 w-4 accent-brand-600" checked={f.accept_terms} onChange={set("accept_terms")} />
          <span>I agree to the Terms and Privacy Policy, and I&apos;ll only add information about myself (or people I&apos;m authorised to act for).</span>
        </label>
        {error && <Alert tone="danger">{error}</Alert>}
        <Button type="submit" className="w-full" loading={loading}>
          Create account
        </Button>
      </form>
      <p className="mt-4 text-center text-sm text-muted">
        Already have an account?{" "}
        <Link href={`/login?next=${encodeURIComponent(next)}`} className="link">
          Sign in
        </Link>
      </p>
    </div>
  );
}

export default function RegisterPage() {
  return (
    <PublicShell>
      <Suspense>
        <RegisterForm />
      </Suspense>
    </PublicShell>
  );
}
