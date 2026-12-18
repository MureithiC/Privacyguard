"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { PublicShell } from "@/components/public-shell";
import { Alert, Button, Field } from "@/components/ui";
import { ApiError, api, errorMessage } from "@/lib/api";
import { safeNext } from "@/lib/countries";

function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const next = safeNext(params.get("next"));
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [otp, setOtp] = useState("");
  const [needOtp, setNeedOtp] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      await api("/auth/login", { body: { email, password, otp: needOtp ? otp : undefined } });
      router.replace(next);
    } catch (err) {
      if (err instanceof ApiError && err.code === "mfa_required") {
        setNeedOtp(true);
      } else {
        setError(errorMessage(err));
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto max-w-md px-4 py-14 sm:px-6">
      <h1 className="text-2xl font-semibold tracking-tight">Sign in</h1>
      {params.get("next") && <p className="mt-2 text-sm text-muted">Sign in to continue. Checking is free; taking action needs an account.</p>}
      <form onSubmit={submit} className="card mt-6 space-y-4 p-6">
        <Field id="email" label="Email">
          <input id="email" type="email" required autoComplete="email" className="input" value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <Field id="password" label="Password">
          <input id="password" type="password" required autoComplete="current-password" className="input" value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        {needOtp && (
          <Field id="otp" label="Authentication code" hint="Enter the 6-digit code from your authenticator app.">
            <input id="otp" inputMode="numeric" autoComplete="one-time-code" pattern="\d{6}" maxLength={6} required autoFocus className="input tracking-widest" value={otp} onChange={(e) => setOtp(e.target.value)} />
          </Field>
        )}
        {error && <Alert tone="danger">{error}</Alert>}
        <Button type="submit" className="w-full" loading={loading}>
          {needOtp ? "Verify and sign in" : "Sign in"}
        </Button>
      </form>
      <p className="mt-4 text-center text-sm text-muted">
        New here?{" "}
        <Link href={`/register?next=${encodeURIComponent(next)}`} className="link">
          Create a free account
        </Link>
      </p>
    </div>
  );
}

export default function LoginPage() {
  return (
    <PublicShell>
      <Suspense>
        <LoginForm />
      </Suspense>
    </PublicShell>
  );
}
