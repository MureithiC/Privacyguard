"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Alert, Badge, Button, EmptyState, PageHeader, Pagination, Spinner, cx } from "@/components/ui";
import { api } from "@/lib/api";
import { relative, severityTone } from "@/lib/format";
import { useResource } from "@/lib/hooks";

export default function AlertsPage() {
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const { data, meta, loading, error, reload } = useResource<any[]>("/alerts", { status, page });

  useEffect(() => {
    api("/notifications/read", { body: {} }).catch(() => {});
  }, []);

  async function ack(id: string) {
    await api(`/alerts/${id}/acknowledge`, { body: {} });
    reload();
  }
  async function toggle(alertId: string, actionId: string, done: boolean) {
    await api(`/alerts/${alertId}/actions/${actionId}?done=${done}`, { body: {} });
    reload();
  }

  return (
    <>
      <PageHeader
        title="Security Alerts"
        description="New breaches, new exposures, reappearing information and overdue requests. Work through the checklist to resolve each alert."
        actions={
          <select className="input w-auto" aria-label="Filter by status" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
            <option value="">All alerts</option>
            <option value="active">Active</option>
            <option value="acknowledged">Acknowledged</option>
            <option value="resolved">Resolved</option>
          </select>
        }
      />
      {loading && !data ? (
        <Spinner />
      ) : error ? (
        <Alert tone="danger">{error}</Alert>
      ) : !data?.length ? (
        <EmptyState title="No alerts">We&apos;ll alert you when something needs your attention.</EmptyState>
      ) : (
        <ul className="space-y-3">
          {data.map((a) => {
            const done = a.actions.filter((x: any) => x.completed_at).length;
            return (
              <li key={a.id} className={cx("card overflow-hidden", a.status === "active" && "ring-1 ring-danger-700/20")}>
                <div className="flex flex-col gap-3 p-5 sm:flex-row sm:items-start sm:justify-between">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge tone={severityTone(a.severity)} className="capitalize">{a.severity}</Badge>
                      <Badge>{a.type.replace("_", " ")}</Badge>
                      <span className="text-xs text-muted">{relative(a.created_at)}</span>
                    </div>
                    <h2 className="mt-2 font-semibold">{a.title}</h2>
                    <p className="mt-1 text-sm text-ink-soft">{a.message}</p>
                    {a.related?.finding_id && <Link className="link mt-2 inline-block text-sm" href={`/app/footprint/${a.related.finding_id}`}>Review finding →</Link>}
                    {a.related?.request_id && <Link className="link mt-2 inline-block text-sm" href={`/app/requests/${a.related.request_id}`}>Open request →</Link>}
                  </div>
                  <div className="flex-none">
                    {a.status === "active" ? (
                      <Button size="sm" variant="secondary" onClick={() => ack(a.id)}>Acknowledge</Button>
                    ) : (
                      <Badge tone={a.status === "resolved" ? "ok" : "neutral"} className="capitalize">{a.status}</Badge>
                    )}
                  </div>
                </div>
                {a.actions.length > 0 && (
                  <div className="border-t border-line bg-canvas/60 px-5 py-4">
                    <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">What to do · {done}/{a.actions.length} done</p>
                    <ul className="space-y-1.5">
                      {a.actions.map((x: any) => (
                        <li key={x.id}>
                          <label className="flex items-center gap-2 text-sm">
                            <input type="checkbox" className="h-4 w-4 accent-brand-600" checked={!!x.completed_at} onChange={(e) => toggle(a.id, x.id, e.target.checked)} />
                            <span className={x.completed_at ? "text-muted line-through" : ""}>{x.title}</span>
                          </label>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {meta?.meta && <Pagination page={page} pageSize={20} total={meta.meta.total} onPage={setPage} />}
    </>
  );
}
