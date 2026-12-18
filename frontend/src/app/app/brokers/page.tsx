"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Alert, Badge, Button, DemoBadge, EmptyState, PageHeader, Pagination, Spinner } from "@/components/ui";
import { ApiError, api, errorMessage } from "@/lib/api";
import { useProfiles, useResource } from "@/lib/hooks";

/**
 * Data broker directory. There is no free, lawful way to search inside every broker's database automatically, so we
 * list the brokers that registered with an official government registry, with their registered privacy contacts, and
 * let the user start an opt-out with each one in a tap. Every request is still reviewed and approved before sending.
 */
export default function BrokersPage() {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [term, setTerm] = useState("");
  const [page, setPage] = useState(1);
  const { data: profiles } = useProfiles();
  const { data, meta, loading, error } = useResource<any[]>("/brokers", { q: term || undefined, page, page_size: 25 });
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<{ text: string; href?: string } | null>(null);

  useEffect(() => {
    const t = setTimeout(() => { setTerm(q.trim()); setPage(1); }, 300);
    return () => clearTimeout(t);
  }, [q]);

  async function optOut(b: any) {
    if (!profiles?.[0]) return;
    setBusy(b.id);
    setErr(null);
    try {
      const r = await api(`/brokers/${b.id}/opt-out`, { body: { profile_id: profiles[0].id } });
      router.push(`/app/requests/${r.data.id}`);
    } catch (e) {
      if (e instanceof ApiError && e.code === "duplicate_request") setErr({ text: e.message, href: `/app/requests/${(e.details as any)?.request_id}` });
      else if (e instanceof ApiError && e.code === "verify_email_first") setErr({ text: e.message, href: "/app/identity" });
      else setErr({ text: errorMessage(e) });
    } finally {
      setBusy(null);
    }
  }

  const m = meta?.meta;
  return (
    <>
      <PageHeader
        title="Data Brokers"
        description="Companies that collect and sell personal information. Ask each one to delete your data. We draft the request; you review and approve it before anything is sent."
      />
      {m?.drop?.eligible && (
        <Alert tone="info" title="You're in California" className="mb-4">
          {m.drop.note}{" "}
          <a href={m.drop.url} target="_blank" rel="noopener noreferrer" className="font-semibold underline">Open DROP</a>
        </Alert>
      )}
      {err && (
        <Alert tone="danger" className="mb-4">
          {err.text} {err.href && <a href={err.href} className="font-semibold underline">Open</a>}
        </Alert>
      )}
      <div className="mb-4">
        <label htmlFor="broker-q" className="sr-only">Search data brokers</label>
        <input
          id="broker-q"
          type="search"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Search by name or website"
          className="input"
        />
        {m?.registry && (
          <p className="mt-2 text-xs text-muted">
            Contacts come from the official{" "}
            <a href={m.registry.url} target="_blank" rel="noopener noreferrer" className="underline">{m.registry.name}</a>, where brokers must register.
            Listing here does not mean a broker holds your data; a request asks them to check and delete it if they do.
          </p>
        )}
      </div>
      {loading && !data ? (
        <Spinner />
      ) : error ? (
        <Alert tone="danger">{error}</Alert>
      ) : !data?.length ? (
        <EmptyState title={term ? "No brokers match" : "No data brokers loaded yet"}>
          {term ? "Try a shorter name or the website address." : "The registry list is imported when the server starts."}
        </EmptyState>
      ) : (
        <ul className="card divide-y divide-line">
          {data.map((b) => (
            <li key={b.id} className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center">
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium">{b.name}</span>
                  {b.is_demo && <DemoBadge />}
                  {b.can_email ? <Badge tone="ok">We can email them</Badge> : <Badge>You send it</Badge>}
                </div>
                <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted">
                  <a href={b.website} target="_blank" rel="noopener noreferrer nofollow" className="underline">{b.domain}</a>
                  {b.rights_page && (
                    <a href={b.rights_page} target="_blank" rel="noopener noreferrer nofollow" className="underline">Their privacy-request page</a>
                  )}
                  {b.source && <span>Source: {b.source}</span>}
                </div>
              </div>
              <Button size="sm" loading={busy === b.id} disabled={!profiles?.[0] || busy !== null} onClick={() => optOut(b)}>
                Request removal
              </Button>
            </li>
          ))}
        </ul>
      )}
      {m && <Pagination page={page} pageSize={25} total={m.total} onPage={setPage} />}
    </>
  );
}
