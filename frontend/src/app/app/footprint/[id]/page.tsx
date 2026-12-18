"use client";

import Link from "next/link";
import { use, useState } from "react";
import { ArchiveCard } from "@/components/archive-card";
import { RequestRemovalButton } from "@/components/request-removal";
import { Alert, Badge, Button, Card, ConfidenceMeter, DemoBadge, PageHeader, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { CATEGORY_LABEL, FINDING_STATUS_LABEL, REQUEST_TYPE_LABEL, STATUS_LABEL, findingTone, fmtDate, humanize, requestTone } from "@/lib/format";
import { useResource } from "@/lib/hooks";

const ASSESSMENTS: [string, string][] = [
  ["personal_exposure", "It exposes my contact details or private information"],
  ["inaccurate", "It's inaccurate"],
  ["outdated", "It's outdated / no longer relevant"],
  ["potentially_unlawful", "It may be defamatory or unlawful"],
  ["public_interest", "It's public-interest journalism"],
  ["historical", "It's legitimate historical reporting"],
];

export default function FindingDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { data: f, loading, error, reload } = useResource<any>(`/findings/${id}`);
  const [note, setNote] = useState<string | null>(null);

  if (loading && !f) return <Spinner />;
  if (error) return <Alert tone="danger">{error}</Alert>;
  if (!f) return null;

  async function act(path: string) {
    await api(`/findings/${id}/${path}`, { body: {} });
    reload();
  }
  async function assess(a: string) {
    await api(`/mentions/${id}/assessment`, { body: { assessment: a } });
    reload();
  }

  return (
    <>
      <Link href={f.kind === "news" ? "/app/news" : "/app/footprint"} className="link text-sm">
        ← Back
      </Link>
      <div className="mt-3">
        <PageHeader
          title={f.title ?? f.domain}
          description={
            <a href={f.source_url} target="_blank" rel="noopener noreferrer nofollow" className="break-all text-brand-700 hover:underline">
              {f.source_url}
            </a>
          }
          actions={<RequestRemovalButton finding={f} onChanged={reload} size="md" />}
        />
      </div>
      <div className="mb-6 flex flex-wrap gap-2">
        <Badge tone="brand">{CATEGORY_LABEL[f.category]}</Badge>
        <Badge tone={findingTone(f.status)}>{FINDING_STATUS_LABEL[f.status]}</Badge>
        {f.is_demo && <DemoBadge />}
      </div>

      {f.reappearance_of_id && (
        <Alert tone="danger" className="mb-6" title="This information reappeared">
          The same details were previously removed from another site.{" "}
          <Link className="underline" href={`/app/footprint/${f.reappearance_of_id}`}>
            See the original finding
          </Link>
          .
        </Alert>
      )}

      <div className="grid gap-6 lg:grid-cols-[1.5fr_1fr] [&>*]:min-w-0">
        <div className="space-y-6">
          <Card title="Why we think this is you">
            <ConfidenceMeter value={f.confidence} band={f.confidence_band} />
            <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-ink-soft">
              {f.match_reasons.map((r: string) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
            {f.exposed_types.length > 0 && (
              <div className="mt-4">
                <p className="text-sm font-medium">Information exposed</p>
                <div className="mt-2 flex flex-wrap gap-2">
                  {f.exposed_types.map((t: string) => (
                    <Badge key={t} tone="warn">{humanize(t)}</Badge>
                  ))}
                </div>
              </div>
            )}
            <div className="mt-5 flex flex-wrap gap-2">
              {f.status !== "confirmed" && !["removal_requested", "removed"].includes(f.status) && (
                <Button size="sm" onClick={() => act("confirm")}>
                  Yes, this is me
                </Button>
              )}
              {!["rejected", "removal_requested", "removed"].includes(f.status) && (
                <Button size="sm" variant="secondary" onClick={() => act("reject")}>
                  Not me
                </Button>
              )}
            </div>
          </Card>

          {f.news && (
            <Card title="About this article">
              <dl className="grid grid-cols-2 gap-3 text-sm">
                <div><dt className="text-muted">Publisher</dt><dd>{f.news.publisher ?? "—"}</dd></div>
                <div><dt className="text-muted">Author</dt><dd>{f.news.author ?? "—"}</dd></div>
                <div><dt className="text-muted">Published</dt><dd>{fmtDate(f.news.published_at)}</dd></div>
                <div><dt className="text-muted">Assessment</dt><dd>{humanize(f.news.assessment)} ({f.news.assessment_source})</dd></div>
              </dl>
              {f.news.context && <blockquote className="mt-4 border-l-2 border-brand-600 pl-3 text-sm italic text-ink-soft">{f.news.context}</blockquote>}
              <p className="mt-4 text-sm font-medium">What kind of content is this?</p>
              <div className="mt-2 grid gap-2">
                {ASSESSMENTS.map(([k, l]) => (
                  <button key={k} onClick={() => assess(k)} className={`rounded-lg border px-3 py-2 text-left text-sm ${f.news.assessment === k ? "border-brand-600 bg-brand-50 font-medium" : "border-line hover:bg-canvas"}`}>
                    {l}
                  </button>
                ))}
              </div>
              {f.news.guidance && <Alert tone="info" className="mt-4">{f.news.guidance}</Alert>}
            </Card>
          )}

          <Card title="Evidence">
            <ul className="space-y-3">
              {f.evidence.map((e: any, i: number) => (
                <li key={i} className="rounded-lg bg-canvas p-3 text-sm">
                  <div className="flex justify-between text-xs text-muted">
                    <span>{humanize(e.kind)}{e.http_status ? ` · HTTP ${e.http_status}` : ""}{e.meta?.simulated ? " · simulated" : ""}</span>
                    <span>{fmtDate(e.captured_at, true)}</span>
                  </div>
                  {e.snippet && <p className="mt-1 text-ink-soft">{e.snippet}</p>}
                </li>
              ))}
            </ul>
          </Card>
        </div>

        <div className="space-y-6">
          <Card title="Recommended action">
            <p className="text-sm font-medium">{f.recommended_action}</p>
            {f.eligibility?.reason && <p className="mt-2 text-sm text-muted">{f.eligibility.reason}</p>}
          </Card>
          <Card title="Website">
            {f.organisation ? (
              <dl className="space-y-2 text-sm">
                <div><dt className="text-muted">Operator</dt><dd>{f.organisation.name}</dd></div>
                <div><dt className="text-muted">Country</dt><dd>{f.organisation.country ?? "Unknown"}</dd></div>
                <div>
                  <dt className="text-muted">Privacy contact</dt>
                  <dd>{f.organisation.has_verified_contact ? <Badge tone="ok">Verified contact on file</Badge> : <Badge>None verified: you&apos;ll send it yourself</Badge>}</dd>
                </div>
              </dl>
            ) : (
              <p className="text-sm text-muted">Unknown operator.</p>
            )}
          </Card>
          <Card title="Removal requests">
            {f.removal_requests.length === 0 ? (
              <p className="text-sm text-muted">None yet.</p>
            ) : (
              <ul className="space-y-2">
                {f.removal_requests.map((r: any) => (
                  <li key={r.id}>
                    <Link href={`/app/requests/${r.id}`} className="flex items-center justify-between gap-2 text-sm hover:underline">
                      {REQUEST_TYPE_LABEL[r.request_type]}
                      <Badge tone={requestTone(r.status)}>{STATUS_LABEL[r.status]}</Badge>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          <ArchiveCard findingId={f.id} isDemo={f.is_demo} />
          <Card title="Private note">
            <textarea className="input min-h-24" aria-label="Private note" defaultValue={f.user_note ?? ""} onChange={(e) => setNote(e.target.value)} />
            <Button size="sm" variant="secondary" className="mt-2" disabled={note === null} onClick={async () => { await api(`/findings/${id}`, { method: "PATCH", body: { note } }); setNote(null); }}>
              Save note
            </Button>
          </Card>
          <p className="text-xs text-muted">{f.provider && <>Found via {SOURCE_LABEL[f.provider] ?? f.provider} · </>}First found {fmtDate(f.first_seen_at)} · last seen {fmtDate(f.last_seen_at)} · last verified {fmtDate(f.last_verified_at)}</p>
        </div>
      </div>
    </>
  );
}

const SOURCE_LABEL: Record<string, string> = {
  user: "you (added manually)", demo: "demo data", brave: "Brave Search", gdelt: "GDELT news search",
  hackernews: "Hacker News search", wikipedia: "Wikipedia search", gravatar: "Gravatar email lookup",
  github: "GitHub username lookup", gitlab: "GitLab username lookup", bluesky: "Bluesky handle lookup",
  mastodon: "Mastodon handle lookup", stackexchange: "Stack Overflow name lookup",
};
