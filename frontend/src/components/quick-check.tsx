"use client";

import { useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { Alert, Badge, Button, ButtonLink, DemoBadge, Field } from "./ui";

type Result = {
  breaches: { count: number; hidden_sensitive: boolean; items: { title: string; domain: string | null; breach_date: string | null; data_classes: string[]; passwords_exposed: boolean }[] } | null;
  footprint: { total: number; by_category: { category: string; label: string; count: number }[]; by_confidence: Record<string, number>; note: string } | null;
  demo_data: boolean;
  errors: string[];
};

const ACT_URL = "/register?next=/app/footprint";

export function QuickCheck() {
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [location, setLocation] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<Result | null>(null);

  async function run(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (!email && !name) {
      setError("Enter your email or your full name.");
      return;
    }
    setLoading(true);
    try {
      const r = await api<Result>("/quick-check", { body: { email: email || null, full_name: name || null, location: location || null } });
      setResult(r.data);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="card overflow-hidden shadow-sm">
      <form onSubmit={run} className="grid gap-4 p-5 sm:p-6" aria-describedby="qc-privacy">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="qc-email" label="Email address">
            <input id="qc-email" type="email" autoComplete="email" className="input" placeholder="you@example.com" value={email} onChange={(e) => setEmail(e.target.value)} />
          </Field>
          <Field id="qc-name" label="Full name">
            <input id="qc-name" autoComplete="name" className="input" placeholder="First and last name" value={name} onChange={(e) => setName(e.target.value)} />
          </Field>
        </div>
        <Field id="qc-loc" label="City (optional)" hint="Helps tell you apart from people with the same name.">
          <input id="qc-loc" autoComplete="address-level2" className="input" placeholder="e.g. Nairobi" value={location} onChange={(e) => setLocation(e.target.value)} />
        </Field>
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <p id="qc-privacy" className="text-xs text-muted">
            No account needed. We don&apos;t store what you type here.
          </p>
          <Button type="submit" size="lg" loading={loading} className="shrink-0 whitespace-nowrap">
            Check my exposure
          </Button>
        </div>
        {error && <Alert tone="danger">{error}</Alert>}
      </form>

      {result && (
        <div className="border-t border-line bg-canvas/60 p-5 sm:p-6" aria-live="polite">
          <div className="mb-4 flex flex-wrap items-center gap-2">
            <h3 className="text-lg font-semibold">Your results</h3>
            {result.demo_data && <DemoBadge />}
          </div>
          {result.demo_data && (
            <p className="mb-4 text-xs text-muted">This environment uses demo providers, so these results are synthetic examples, not real records.</p>
          )}
          <div className="grid gap-4 md:grid-cols-2">
            {result.breaches && (
              <div className="card p-4">
                <div className="flex items-baseline justify-between">
                  <p className="font-semibold">Data breaches</p>
                  <Badge tone={result.breaches.count ? "danger" : "ok"}>{result.breaches.count ? `${result.breaches.count} found` : "None found"}</Badge>
                </div>
                <ul className="mt-3 divide-y divide-line">
                  {result.breaches.items.map((b) => (
                    <li key={b.title} className="py-2.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-sm font-medium">{b.title}</span>
                        <span className="text-xs text-muted">{b.breach_date?.slice(0, 7)}</span>
                      </div>
                      <p className="mt-0.5 text-xs text-muted">{b.data_classes.join(", ")}</p>
                      {b.passwords_exposed && <p className="mt-1 text-xs font-medium text-danger-700">Passwords were exposed: change this password now.</p>}
                    </li>
                  ))}
                </ul>
                {result.breaches.hidden_sensitive && (
                  <p className="mt-2 text-xs text-muted">Some breaches are sensitive and only shown after you verify that you own this email.</p>
                )}
                <ButtonLink href="/register?next=/app/breaches" variant="secondary" size="sm" className="mt-3 w-full">
                  Monitor this email for new breaches
                </ButtonLink>
              </div>
            )}
            {result.footprint && (
              <div className="card p-4">
                <div className="flex items-baseline justify-between">
                  <p className="font-semibold">Where you appear online</p>
                  <Badge tone={result.footprint.total ? "warn" : "ok"}>{result.footprint.total} places</Badge>
                </div>
                <ul className="mt-3 space-y-2">
                  {result.footprint.by_category.map((c) => (
                    <li key={c.category} className="flex items-center justify-between gap-3 text-sm">
                      <span>{c.label}</span>
                      <span className="flex items-center gap-3">
                        <span className="font-semibold tabular-nums">{c.count}</span>
                        <a href={ACT_URL} className="link whitespace-nowrap text-xs">
                          Request removal
                        </a>
                      </span>
                    </li>
                  ))}
                  {!result.footprint.by_category.length && <li className="text-sm text-muted">Nothing obvious found. Monitoring catches new exposures later.</li>}
                </ul>
                <p className="mt-3 text-xs text-muted">{result.footprint.note}</p>
              </div>
            )}
          </div>
          {result.errors.map((e) => (
            <Alert key={e} tone="warn" className="mt-3">
              {e}
            </Alert>
          ))}
          <div className="mt-5 flex flex-col items-start justify-between gap-3 rounded-xl bg-ink p-5 text-white sm:flex-row sm:items-center">
            <div>
              <p className="font-semibold">See exactly where, and get it removed</p>
              <p className="text-sm text-white/75">Create a free account, verify it&apos;s you, and send removal requests in a few clicks.</p>
            </div>
            <ButtonLink href={ACT_URL} size="lg" className="bg-white !text-ink hover:bg-brand-50">
              Create free account
            </ButtonLink>
          </div>
        </div>
      )}
    </div>
  );
}
