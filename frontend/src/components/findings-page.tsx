"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { AddPageButton } from "@/components/add-page";
import { RequestRemovalButton } from "@/components/request-removal";
import { Alert, Badge, Button, ConfidenceMeter, DemoBadge, EmptyState, PageHeader, Pagination, Spinner } from "@/components/ui";
import { api, errorMessage } from "@/lib/api";
import { CATEGORY_LABEL, FINDING_STATUS_LABEL, findingTone, humanize, relative } from "@/lib/format";
import { useProfiles, useResource } from "@/lib/hooks";

function FootprintInner({ kind, title, description }: { kind?: "news"; title: string; description: string }) {
  const params = useSearchParams();
  const router = useRouter();
  const [filters, setFilters] = useState({
    category: params.get("category") ?? "",
    status: params.get("status") ?? "",
    band: "",
    q: "",
    sort: "confidence",
    page: 1,
  });
  const { data: profiles } = useProfiles();
  const { data, meta, loading, error, reload } = useResource<any[]>("/findings", { ...filters, kind, page_size: 20 });
  const [scanning, setScanning] = useState(false);
  const [scanMsg, setScanMsg] = useState<{ tone: "ok" | "danger" | "warn"; text: string } | null>(null);
  const set = (k: string, v: string) => setFilters((f) => ({ ...f, [k]: v, page: 1 }));

  async function runScan() {
    if (!profiles?.[0]) return;
    setScanning(true);
    setScanMsg(null);
    try {
      let j = (await api("/scans", { body: { profile_id: profiles[0].id } })).data;
      // With a background worker the scan is queued; poll until it finishes (up to ~2 minutes).
      for (let i = 0; i < 120 && (j.status === "queued" || j.status === "running"); i++) {
        await new Promise((res) => setTimeout(res, i < 10 ? 500 : 1500));
        j = (await api(`/scans/${j.id}`)).data;
      }
      if (j.status === "queued" || j.status === "running") {
        setScanMsg({ tone: "warn", text: "The scan is still running. New findings will appear here when it finishes." });
        return;
      }
      if (j.status === "failed") setScanMsg({ tone: "danger", text: j.provider_errors?.[0]?.error ?? "The scan failed." });
      else setScanMsg({ tone: j.status === "partial" ? "warn" : "ok", text: `Scan ${j.status}: ${j.findings_new} new, ${j.findings_updated} updated.` });
      await reload();
    } catch (e) {
      setScanMsg({ tone: "danger", text: errorMessage(e) });
    } finally {
      setScanning(false);
    }
  }

  async function reject(id: string) {
    await api(`/findings/${id}/reject`, { body: {} });
    reload();
  }
  async function confirmMatch(id: string) {
    await api(`/findings/${id}/confirm`, { body: {} });
    reload();
  }

  return (
    <>
      <PageHeader
        title={title}
        description={description}
        actions={
          <div className="flex flex-wrap gap-2">
            {kind !== "news" && <AddPageButton profileId={profiles?.[0]?.id} />}
            <Button onClick={runScan} loading={scanning}>
              {scanning ? "Scanning…" : "Run a scan"}
            </Button>
          </div>
        }
      />
      {scanMsg && (
        <Alert tone={scanMsg.tone} className="mb-4">
          {scanMsg.text}
        </Alert>
      )}

      <div className="card mb-4 grid gap-3 p-3 sm:grid-cols-2 lg:grid-cols-5" role="search">
        <input className="input lg:col-span-2" placeholder="Search site or title…" aria-label="Search findings" value={filters.q} onChange={(e) => set("q", e.target.value)} />
        {!kind && (
          <select className="input" aria-label="Category" value={filters.category} onChange={(e) => set("category", e.target.value)}>
            <option value="">All categories</option>
            {Object.entries(CATEGORY_LABEL).map(([k, v]) => (
              <option key={k} value={k}>{v}</option>
            ))}
          </select>
        )}
        <select className="input" aria-label="Status" value={filters.status} onChange={(e) => set("status", e.target.value)}>
          <option value="">Any status</option>
          {Object.entries(FINDING_STATUS_LABEL).map(([k, v]) => (
            <option key={k} value={k}>{v}</option>
          ))}
        </select>
        <select className="input" aria-label="Sort" value={filters.sort} onChange={(e) => set("sort", e.target.value)}>
          <option value="confidence">Best match first</option>
          <option value="newest">Newest first</option>
          <option value="oldest">Oldest first</option>
          <option value="domain">Website A–Z</option>
        </select>
      </div>

      {loading && !data ? (
        <Spinner />
      ) : error ? (
        <Alert tone="danger">{error}</Alert>
      ) : !data?.length ? (
        <EmptyState title="No findings yet" action={<Button onClick={runScan} loading={scanning}>Run your first scan</Button>}>
          Scans search for your verified details across search engines, people-search sites, data brokers, news and forums.
        </EmptyState>
      ) : (
        <ul className="space-y-3">
          {data.map((f) => (
            <li key={f.id} className="card p-4">
              <div className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone="brand">{CATEGORY_LABEL[f.category] ?? f.category}</Badge>
                    <Badge tone={findingTone(f.status)}>{FINDING_STATUS_LABEL[f.status]}</Badge>
                    {f.is_demo && <DemoBadge />}
                    {f.reappearance_of_id && <Badge tone="danger">Reappeared</Badge>}
                  </div>
                  <Link href={`/app/footprint/${f.id}`} className="mt-2 block font-semibold hover:underline">
                    {f.title ?? f.domain}
                  </Link>
                  <p className="truncate text-xs text-muted">{f.source_url}</p>
                  {kind === "news" && f.news && (
                    <p className="mt-1 text-xs text-muted">
                      {f.news.publisher}
                      {f.news.author ? ` · ${f.news.author}` : ""}
                      {f.news.published_at ? ` · ${new Date(f.news.published_at).toLocaleDateString()}` : ""} · {humanize(f.news.assessment)}
                    </p>
                  )}
                  <p className="mt-2 line-clamp-2 text-sm text-ink-soft">{f.description}</p>
                  <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted">
                    <ConfidenceMeter value={f.confidence} band={f.confidence_band} />
                    {f.exposed_types.length > 0 && <span>Exposes: {f.exposed_types.map(humanize).join(", ")}</span>}
                    <span>Found {relative(f.first_seen_at)}</span>
                  </div>
                  {f.recommended_action && <p className="mt-2 text-xs font-medium text-brand-700">→ {f.recommended_action}</p>}
                </div>
                <div className="flex flex-none flex-wrap gap-2 md:flex-col md:items-end">
                  <RequestRemovalButton finding={f} onChanged={reload} />
                  {f.status === "new" && (
                    <Button size="sm" variant="secondary" onClick={() => confirmMatch(f.id)}>
                      It&apos;s me
                    </Button>
                  )}
                  {!["rejected", "removal_requested", "removed"].includes(f.status) && (
                    <Button size="sm" variant="ghost" onClick={() => reject(f.id)}>
                      Not me
                    </Button>
                  )}
                  <Button size="sm" variant="ghost" onClick={() => router.push(`/app/footprint/${f.id}`)}>
                    Details
                  </Button>
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}
      {meta?.meta && <Pagination page={filters.page} pageSize={20} total={meta.meta.total} onPage={(p) => setFilters((f) => ({ ...f, page: p }))} />}
    </>
  );
}

export function FindingsPage(props: { kind?: "news"; title: string; description: string }) {
  return (
    <Suspense fallback={<Spinner />}>
      <FootprintInner {...props} />
    </Suspense>
  );
}
