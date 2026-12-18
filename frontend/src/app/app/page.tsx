"use client";

import Link from "next/link";
import { Alert, Badge, ButtonLink, Card, PageHeader, Spinner, Stat } from "@/components/ui";
import { CATEGORY_LABEL, relative } from "@/lib/format";
import { useResource, useSession } from "@/lib/hooks";

export default function Overview() {
  const { me } = useSession();
  const { data: d, loading, error } = useResource<any>("/dashboard/overview");
  const { data: activity } = useResource<any[]>("/activity");

  if (loading && !d) return <Spinner />;
  if (error) return <Alert tone="danger">{error}</Alert>;
  if (!d) return null;
  const cats = Object.entries(d.by_category as Record<string, number>).sort((a, b) => b[1] - a[1]);
  const maxCat = Math.max(1, ...cats.map(([, n]) => n));

  return (
    <>
      <PageHeader
        title={`Hello${me?.display_name ? `, ${me.display_name}` : ""}`}
        description="Your privacy at a glance: what we found, what you've asked to remove, and what needs your attention."
        actions={<ButtonLink href="/app/footprint">Run a scan</ButtonLink>}
      />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Exposures found" value={d.total_exposures} hint={`${d.to_review} to review`} />
        <Stat label="Confirmed as you" value={d.confirmed_exposures} />
        <Stat label="Pending requests" value={d.pending_requests} tone={d.pending_requests ? "warn" : undefined} />
        <Stat label="Removed" value={d.removed_records} hint={`${d.verified_removals} verified by re-check`} tone="ok" />
        <Stat label="Rejected requests" value={d.rejected_requests} tone={d.rejected_requests ? "danger" : undefined} />
        <Stat label="Active alerts" value={d.active_alerts} tone={d.active_alerts ? "danger" : undefined} />
        <Stat label="Breaches" value={d.breaches} />
        <div className="card p-4">
          <p className="text-xs font-medium uppercase tracking-wide text-muted">Protection progress</p>
          <p className="mt-1 text-2xl font-semibold tabular-nums text-brand-700">{d.protection_progress}%</p>
          <div className="mt-2 h-2 overflow-hidden rounded-full bg-line" role="progressbar" aria-valuenow={d.protection_progress} aria-valuemin={0} aria-valuemax={100} aria-label="Protection progress">
            <div className="h-full rounded-full bg-brand-600" style={{ width: `${d.protection_progress}%` }} />
          </div>
          <p className="mt-1 text-xs text-muted">Confirmed exposures that are now removed</p>
        </div>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-[1.2fr_1fr]">
        <Card title="Recommended next steps">
          {d.recommendations.length === 0 ? (
            <p className="text-sm text-muted">You&apos;re all caught up. We&apos;ll keep monitoring.</p>
          ) : (
            <ul className="divide-y divide-line">
              {d.recommendations.map((r: any) => (
                <li key={r.code} className="flex items-center justify-between gap-4 py-3 first:pt-0 last:pb-0">
                  <div>
                    <p className="text-sm font-medium">{r.title}</p>
                    <p className="text-xs text-muted">{r.why}</p>
                  </div>
                  <ButtonLink href={r.href} variant="secondary" size="sm">
                    Go
                  </ButtonLink>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card title="Where you're exposed">
          {cats.length === 0 ? (
            <p className="text-sm text-muted">No exposures yet. Run a scan to find out.</p>
          ) : (
            <ul className="space-y-2.5">
              {cats.map(([c, n]) => (
                <li key={c}>
                  <Link href={`/app/footprint?category=${c}`} className="group block">
                    <div className="flex justify-between text-sm">
                      <span className="group-hover:underline">{CATEGORY_LABEL[c] ?? c}</span>
                      <span className="font-semibold tabular-nums">{n}</span>
                    </div>
                    <div className="mt-1 h-1.5 rounded-full bg-line">
                      <div className="h-full rounded-full bg-brand-600" style={{ width: `${(n / maxCat) * 100}%` }} />
                    </div>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      <Card title="Recent activity" className="mt-6">
        {!activity?.length ? (
          <p className="text-sm text-muted">Nothing yet.</p>
        ) : (
          <ul className="divide-y divide-line">
            {activity.map((a, i) => (
              <li key={i} className="flex items-center justify-between gap-3 py-2.5 text-sm first:pt-0 last:pb-0">
                <Link href={a.href} className="flex items-center gap-2 hover:underline">
                  <Badge tone={a.type === "scan" ? "info" : "brand"}>{a.type}</Badge>
                  {a.text}
                </Link>
                <span className="whitespace-nowrap text-xs text-muted">{relative(a.at)}</span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </>
  );
}
