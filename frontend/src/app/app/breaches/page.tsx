"use client";

import Link from "next/link";
import { useState } from "react";
import { Alert, Badge, Button, ButtonLink, Card, DemoBadge, EmptyState, PageHeader, Spinner } from "@/components/ui";
import { api, errorMessage } from "@/lib/api";
import { fmtDate, severityTone } from "@/lib/format";
import { useProfiles, useResource } from "@/lib/hooks";

export default function BreachesPage() {
  const { data: profiles } = useProfiles();
  const { data, loading, error, reload } = useResource<any[]>("/breaches");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ tone: "ok" | "danger"; text: string } | null>(null);
  const verifiedEmails = profiles?.flatMap((p) => p.identifiers.filter((i: any) => i.type === "email" && i.verification_status === "verified")) ?? [];

  async function check() {
    if (!profiles?.[0]) return;
    setBusy(true);
    setMsg(null);
    try {
      const r = await api("/breaches/check", { body: { profile_id: profiles[0].id } });
      setMsg({ tone: "ok", text: `Checked ${r.data.emails_checked} email(s): ${r.data.new_findings} new breach(es).` });
      reload();
    } catch (e) {
      setMsg({ tone: "danger", text: errorMessage(e) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader
        title="Breach Monitoring"
        description="We check your verified email addresses against known data breaches using public breach databases, and alert you to new ones. We never store or show passwords."
        actions={
          <>
            <ButtonLink href="/password-check" variant="secondary">Check a password</ButtonLink>
            <Button onClick={check} loading={busy}>Check now</Button>
          </>
        }
      />
      <Card title="Monitored emails" className="mb-6">
        {verifiedEmails.length ? (
          <div className="flex flex-wrap gap-2">
            {verifiedEmails.map((e: any) => <Badge key={e.id} tone="ok">{e.value}</Badge>)}
          </div>
        ) : (
          <p className="text-sm text-muted">No verified emails yet. <Link href="/app/identity" className="link">Verify an email</Link> to start monitoring.</p>
        )}
      </Card>
      {msg && <Alert tone={msg.tone} className="mb-4">{msg.text}</Alert>}
      {loading && !data ? (
        <Spinner />
      ) : error ? (
        <Alert tone="danger">{error}</Alert>
      ) : !data?.length ? (
        <EmptyState title="No breaches found">Good news so far. We&apos;ll keep checking on your monitoring schedule.</EmptyState>
      ) : (
        <ul className="space-y-3">
          {data.map((b) => (
            <li key={b.id} className="card p-5">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-base font-semibold">{b.breach.title}</h2>
                <Badge tone={severityTone(b.severity)} className="capitalize">{b.severity}</Badge>
                {b.breach.is_sensitive && <Badge tone="danger">Sensitive</Badge>}
                {!b.breach.is_verified && <Badge>Unverified breach</Badge>}
                {b.breach.is_demo && <DemoBadge />}
              </div>
              <p className="mt-1 text-sm text-muted">
                {b.identifier} · breached {fmtDate(b.breach.breach_date)} · {b.breach.pwn_count?.toLocaleString() ?? "?"} accounts · {b.breach.domain ?? "unknown domain"}
              </p>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {b.breach.data_classes.map((d: string) => <Badge key={d} tone={d === "Passwords" ? "danger" : "neutral"}>{d}</Badge>)}
              </div>
              {b.breach.description && <p className="mt-3 text-sm text-ink-soft">{b.breach.description}</p>}
              <p className="mt-3 text-xs text-muted">Source: {({ hibp: "Have I Been Pwned", xposedornot: "XposedOrNot", demo: "Demo data" } as Record<string, string>)[b.breach.provider] ?? b.breach.provider}</p>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
