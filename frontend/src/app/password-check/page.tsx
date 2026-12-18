"use client";

import { useState } from "react";
import { PublicShell } from "@/components/public-shell";
import { Alert, Button, Field } from "@/components/ui";

// k-anonymity (FR-QC-5): SHA-1 is computed in the browser; only the first 5 hex characters are sent
// to the Pwned Passwords range API. The password never reaches PrivacyGuard or anyone else.
async function sha1Hex(text: string): Promise<string> {
  const buf = await crypto.subtle.digest("SHA-1", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(buf)).map((b) => b.toString(16).padStart(2, "0")).join("").toUpperCase();
}

export default function PasswordCheck() {
  const [pw, setPw] = useState("");
  const [show, setShow] = useState(false);
  const [state, setState] = useState<{ count: number; prefix: string } | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function check(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setState(null);
    if (!pw) return;
    setLoading(true);
    try {
      const hash = await sha1Hex(pw);
      const prefix = hash.slice(0, 5);
      const suffix = hash.slice(5);
      const res = await fetch(`https://api.pwnedpasswords.com/range/${prefix}`, { headers: { "Add-Padding": "true" }, referrerPolicy: "no-referrer" });
      if (!res.ok) throw new Error();
      const body = await res.text();
      const line = body.split("\n").find((l) => l.split(":")[0].trim() === suffix);
      setState({ count: line ? parseInt(line.split(":")[1], 10) : 0, prefix });
    } catch {
      setError("Couldn't reach the Pwned Passwords service. Check your connection and try again.");
    } finally {
      setLoading(false);
      setPw("");
    }
  }

  return (
    <PublicShell>
      <div className="mx-auto max-w-xl px-4 py-14 sm:px-6">
        <h1 className="text-3xl font-semibold tracking-tight">Has your password been leaked?</h1>
        <p className="mt-3 text-ink-soft">
          Check a password against hundreds of millions of passwords exposed in data breaches. Your password is hashed on this device, and only the first 5 characters of the hash are sent. PrivacyGuard never sees it.
        </p>
        <form onSubmit={check} className="card mt-6 space-y-4 p-6">
          <Field id="pw" label="Password to check">
            <div className="flex gap-2">
              <input id="pw" type={show ? "text" : "password"} autoComplete="off" className="input" value={pw} onChange={(e) => setPw(e.target.value)} />
              <Button type="button" variant="secondary" onClick={() => setShow((s) => !s)} aria-pressed={show}>
                {show ? "Hide" : "Show"}
              </Button>
            </div>
          </Field>
          <Button type="submit" loading={loading} disabled={!pw}>
            Check password
          </Button>
          <p className="text-xs text-muted">Tip: there's no need to type your real password into any website to check it. You can check a password you're thinking of using instead.</p>
        </form>
        <div aria-live="polite" className="mt-4">
          {error && <Alert tone="danger">{error}</Alert>}
          {state && state.count > 0 && (
            <Alert tone="danger" title={`This password has appeared ${state.count.toLocaleString()} times in breaches.`}>
              Don&apos;t use it. If you use it anywhere, change it now, starting with your email and banking accounts. Use a password manager to create unique passwords.
            </Alert>
          )}
          {state && state.count === 0 && (
            <Alert tone="ok" title="Not found in known breaches.">
              That doesn&apos;t guarantee it&apos;s strong. Use long, unique passwords for every account.
            </Alert>
          )}
          {state && <p className="mt-2 text-xs text-muted">Only the hash prefix {state.prefix} was sent.</p>}
        </div>
      </div>
    </PublicShell>
  );
}
