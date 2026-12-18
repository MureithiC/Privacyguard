"use client";

import Link from "next/link";
import { useState } from "react";
import { Alert, Badge, DemoBadge, EmptyState, PageHeader, Pagination, Spinner, ButtonLink, cx } from "@/components/ui";
import { REQUEST_TYPE_LABEL, STATUS_LABEL, fmtDate, requestTone } from "@/lib/format";
import { useResource } from "@/lib/hooks";

const TABS = [
  ["all", "All"],
  ["action_needed", "Needs you"],
  ["in_progress", "In progress"],
  ["resolved", "Resolved"],
] as const;

export default function RequestsPage() {
  const [group, setGroup] = useState<string>("all");
  const [page, setPage] = useState(1);
  const { data, meta, loading, error } = useResource<any[]>("/removal-requests", { group, page, page_size: 20 });

  return (
    <>
      <PageHeader title="Removal Requests" description="Every request you've drafted or sent, from approval to verified removal. Sending a request doesn't guarantee removal; we re-check the page to confirm." />
      <div className="mb-4 flex gap-1 rounded-lg border border-line bg-white p-1 text-sm" role="tablist" aria-label="Filter requests">
        {TABS.map(([k, l]) => (
          <button key={k} role="tab" aria-selected={group === k} onClick={() => { setGroup(k); setPage(1); }} className={cx("flex-1 rounded-md px-3 py-1.5", group === k ? "bg-brand-600 font-semibold text-white" : "text-ink-soft hover:bg-canvas")}>
            {l}
          </button>
        ))}
      </div>
      {loading && !data ? (
        <Spinner />
      ) : error ? (
        <Alert tone="danger">{error}</Alert>
      ) : !data?.length ? (
        <EmptyState title="No requests here" action={<ButtonLink href="/app/footprint">Go to your findings</ButtonLink>}>
          Use the &quot;Request removal&quot; button next to any finding to start one.
        </EmptyState>
      ) : (
        <div className="card overflow-x-auto">
          <table className="w-full min-w-[40rem] text-sm">
            <thead className="bg-canvas text-left text-xs uppercase tracking-wide text-muted">
              <tr>
                <th className="px-4 py-2.5 font-medium">Website</th>
                <th className="hidden px-4 py-2.5 font-medium md:table-cell">Request</th>
                <th className="px-4 py-2.5 font-medium">Status</th>
                <th className="hidden px-4 py-2.5 font-medium sm:table-cell">Response due</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {data.map((r) => (
                <tr key={r.id} className="hover:bg-canvas/60">
                  <td className="px-4 py-3">
                    <Link href={`/app/requests/${r.id}`} className="font-medium hover:underline">
                      {r.organisation?.name ?? r.finding?.domain}
                    </Link>
                    <div className="mt-0.5 flex gap-2 text-xs text-muted">
                      {r.channel === "manual" ? "You send it" : r.channel === "email" ? "Sent by email" : "Portal"}
                      {r.finding?.is_demo && <DemoBadge />}
                    </div>
                  </td>
                  <td className="hidden px-4 py-3 md:table-cell">{REQUEST_TYPE_LABEL[r.request_type]}</td>
                  <td className="px-4 py-3">
                    <Badge tone={requestTone(r.status)}>{STATUS_LABEL[r.status]}</Badge>
                  </td>
                  <td className="hidden px-4 py-3 text-muted sm:table-cell">{fmtDate(r.due_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {meta?.meta && <Pagination page={page} pageSize={20} total={meta.meta.total} onPage={setPage} />}
    </>
  );
}
