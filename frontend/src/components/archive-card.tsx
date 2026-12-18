"use client";

import { useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { Badge, Button, Card } from "./ui";

/** Whether the Internet Archive holds a copy of the page. Checked on request to respect the archive's free service. */
export function ArchiveCard({ findingId, isDemo }: { findingId: string; isDemo?: boolean }) {
  const [st, setSt] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function check() {
    setBusy(true);
    setErr(null);
    try {
      setSt((await api(`/findings/${findingId}/archive`)).data);
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title="Archived copies">
      {!st ? (
        <>
          <p className="text-sm text-muted">
            Removed pages can survive in the Internet Archive. Check whether it holds a copy of this page.
          </p>
          {err && <p className="mt-2 text-sm text-danger-700" role="alert">{err}</p>}
          <Button size="sm" variant="secondary" className="mt-3" loading={busy} onClick={check} disabled={isDemo}>
            Check the Internet Archive
          </Button>
          {isDemo && <p className="mt-2 text-xs text-muted">Not available for demo data.</p>}
        </>
      ) : st.error || st.archived === null ? (
        <p className="text-sm text-muted" role="status">{st.error ?? st.note ?? "Couldn't check right now."} Try again later.</p>
      ) : st.archived ? (
        <div className="min-w-0 space-y-2 text-sm [overflow-wrap:anywhere]" role="status">
          <Badge tone="warn">Archived copy found</Badge>
          <p>
            Closest copy{st.captured_at ? ` from ${fmtDate(st.captured_at)}` : ""}:{" "}
            <a href={st.snapshot_url} target="_blank" rel="noopener noreferrer nofollow" className="font-medium underline">open archived page</a>
          </p>
          <ul className="list-disc space-y-1 pl-5 text-ink-soft">
            {st.guidance.map((g: string) => <li key={g}>{g}</li>)}
          </ul>
          {st.draft && <Draft draft={st.draft} />}
          <p className="text-xs text-muted">
            Source:{" "}
            <a href={st.help_url} target="_blank" rel="noopener noreferrer" className="underline">Internet Archive help: removal requests</a>.
            For intimate images shared without consent, use{" "}
            <a href={st.intimate_images_url} target="_blank" rel="noopener noreferrer" className="underline">their dedicated page</a>.
          </p>
        </div>
      ) : (
        <p className="text-sm" role="status"><Badge tone="ok">No archived copy found</Badge></p>
      )}
    </Card>
  );
}

function Draft({ draft }: { draft: { to: string; subject: string; body: string } }) {
  const [copied, setCopied] = useState(false);
  const mailto = `mailto:${draft.to}?subject=${encodeURIComponent(draft.subject)}&body=${encodeURIComponent(draft.body)}`;
  return (
    <div className="min-w-0 rounded-lg border border-line bg-canvas p-3">
      <p className="text-xs text-muted">To: {draft.to} · Subject: {draft.subject}</p>
      <pre className="mt-2 max-h-56 overflow-auto whitespace-pre-wrap font-sans text-xs text-ink [overflow-wrap:anywhere]">{draft.body}</pre>
      <div className="mt-2 flex flex-wrap gap-2">
        <Button size="sm" variant="secondary" onClick={async () => { await navigator.clipboard.writeText(`${draft.subject}\n\n${draft.body}`); setCopied(true); }}>
          {copied ? "Copied" : "Copy text"}
        </Button>
        <a href={mailto} className="inline-flex min-h-9 items-center rounded-lg border border-line bg-white px-3 text-sm font-medium hover:bg-canvas">
          Open in email app
        </a>
      </div>
    </div>
  );
}
