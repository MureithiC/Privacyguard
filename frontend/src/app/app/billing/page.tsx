"use client";

import { useState } from "react";
import { Alert, Badge, Button, PageHeader, Spinner, cx } from "@/components/ui";
import { api, errorMessage } from "@/lib/api";
import { useMeta, useResource, useSession } from "@/lib/hooks";

const CURRENCIES = ["USD", "EUR", "GBP", "KES"];
const fmt = (minor: number, cur: string) => new Intl.NumberFormat(undefined, { style: "currency", currency: cur, maximumFractionDigits: cur === "KES" ? 0 : 2 }).format(minor / 100);

export default function BillingPage() {
  const { me, refresh } = useSession();
  const { data: plans, loading } = useResource<any[]>("/billing/plans");
  const { data: sub, reload } = useResource<any>("/billing/subscription");
  const [cur, setCur] = useState("USD");
  const [msg, setMsg] = useState<{ tone: "ok" | "danger" | "warn"; text: string } | null>(null);
  const meta = useMeta();

  async function choose(code: string) {
    setMsg(null);
    try {
      const r = await api("/billing/plan", { body: { plan_code: code } });
      await Promise.all([refresh(), reload()]);
      setMsg(r.data.demo_switch ? { tone: "warn", text: "Plan switched in demo mode. No payment was taken: payments aren't enabled in this build." } : { tone: "ok", text: "Plan updated." });
    } catch (e) {
      setMsg({ tone: "danger", text: errorMessage(e) });
    }
  }

  if (meta?.all_free) {
    const e = sub?.entitlements;
    return (
      <>
        <PageHeader title="Plan" description="PrivacyGuard is free for everyone. There is nothing to pay and no card to add." />
        <div className="card max-w-xl p-5">
          <div className="flex items-center justify-between">
            <p className="font-semibold">Free for everyone</p>
            <Badge tone="brand">Your plan</Badge>
          </div>
          {e && (
            <ul className="mt-4 space-y-1.5 text-sm text-ink-soft">
              <li>Up to {e.profiles} people you&apos;re authorised to act for</li>
              <li>{e.scans_per_month} scans a month</li>
              <li>{e.requests_per_month} removal requests a month</li>
              <li>{e.monitored_emails} monitored emails</li>
              <li>News &amp; mentions, automatic follow-ups</li>
            </ul>
          )}
          <p className="mt-4 text-xs text-muted">These fair-use limits protect the free data sources we rely on. Tell us if they get in your way.</p>
        </div>
      </>
    );
  }
  if (loading && !plans) return <Spinner />;
  return (
    <>
      <PageHeader
        title="Subscription & Billing"
        description="Upgrade for more scans, faster monitoring and more removal requests. Billing details are handled by our payment provider and never stored with your identity data."
        actions={
          <select className="input w-auto" aria-label="Currency" value={cur} onChange={(e) => setCur(e.target.value)}>
            {CURRENCIES.map((c) => <option key={c}>{c}</option>)}
          </select>
        }
      />
      {sub && !sub.payments_enabled && <Alert tone="info" className="mb-4">{sub.note}</Alert>}
      {msg && <Alert tone={msg.tone} className="mb-4">{msg.text}</Alert>}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {plans?.map((p) => {
          const current = p.code === me?.plan_code;
          const e = p.entitlements;
          return (
            <div key={p.code} className={cx("card flex flex-col p-5", current && "ring-2 ring-brand-600")}>
              <div className="flex items-center justify-between">
                <p className="font-semibold">{p.name}</p>
                {current && <Badge tone="brand">Current</Badge>}
              </div>
              <p className="mt-2 text-2xl font-semibold tabular-nums">
                {fmt(p.prices[cur] ?? 0, cur)}
                <span className="text-sm font-normal text-muted">/mo</span>
              </p>
              <ul className="mt-4 flex-1 space-y-1.5 text-sm text-ink-soft">
                <li>{e.profiles} {e.profiles === 1 ? "person" : "people"}</li>
                <li>{e.scans_per_month} scans / month</li>
                <li>{e.requests_per_month >= 1000 ? "Unlimited" : e.requests_per_month} removal requests / month</li>
                <li>Rediscovery every {e.min_monitor_hours >= 720 ? "month" : e.min_monitor_hours >= 168 ? "week" : "day"}</li>
                <li>{e.monitored_emails} monitored email{e.monitored_emails === 1 ? "" : "s"}</li>
                {e.auto_follow_up && <li>Automatic follow-ups</li>}
              </ul>
              <Button className="mt-5" variant={current ? "secondary" : "primary"} disabled={current} onClick={() => choose(p.code)}>
                {current ? "Your plan" : `Switch to ${p.name}`}
              </Button>
            </div>
          );
        })}
      </div>
    </>
  );
}
