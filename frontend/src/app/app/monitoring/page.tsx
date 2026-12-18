"use client";

import { useState } from "react";
import { Alert, Button, Card, PageHeader, Spinner } from "@/components/ui";
import { api, errorMessage } from "@/lib/api";
import { fmtDate, relative } from "@/lib/format";
import { useResource } from "@/lib/hooks";

const KIND: Record<string, { title: string; desc: string }> = {
  rescan: { title: "Rediscovery scan", desc: "Searches again for new pages that expose you, and spots information that reappears after removal." },
  breach_check: { title: "Breach check", desc: "Checks your verified emails for newly reported breaches." },
  url_recheck: { title: "Page re-check", desc: "Revisits known pages to see if content changed or was removed, and verifies removal requests." },
};
const OPTIONS = [24, 72, 168, 336, 720];
const label = (h: number) => (h < 168 ? `Every ${h / 24} day${h === 24 ? "" : "s"}` : h === 168 ? "Weekly" : h === 336 ? "Every 2 weeks" : "Monthly");

export default function MonitoringPage() {
  const { data, meta, loading, error, reload } = useResource<any[]>("/monitoring");
  const [msg, setMsg] = useState<{ tone: "ok" | "danger"; text: string } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const min = meta?.meta?.min_interval_hours ?? 24;

  async function update(id: string, body: any) {
    setMsg(null);
    try {
      await api("/monitoring", { body: { schedule_id: id, ...body } });
      reload();
    } catch (e) {
      setMsg({ tone: "danger", text: errorMessage(e) });
    }
  }
  async function runNow(s: any) {
    setBusy(s.id);
    setMsg(null);
    try {
      const r = await api("/monitoring/run", { body: { profile_id: s.profile_id, kind: s.kind } });
      setMsg({ tone: "ok", text: `Done: ${JSON.stringify(r.data).replace(/[{}"]/g, "").replace(/,/g, ", ").replace(/_/g, " ")}` });
      reload();
    } catch (e) {
      setMsg({ tone: "danger", text: errorMessage(e) });
    } finally {
      setBusy(null);
    }
  }

  if (loading && !data) return <Spinner />;
  if (error) return <Alert tone="danger">{error}</Alert>;
  return (
    <>
      <PageHeader title="Monitoring Settings" description="PrivacyGuard keeps watching after the first scan. Choose how often each check runs; your plan sets the fastest rediscovery frequency." />
      {msg && <Alert tone={msg.tone} className="mb-4">{msg.text}</Alert>}
      <div className="grid gap-4 md:grid-cols-3">
        {data?.map((s) => (
          <Card key={s.id} title={KIND[s.kind].title} action={
            <label className="flex items-center gap-2 text-xs">
              <input type="checkbox" className="h-4 w-4 accent-brand-600" checked={s.enabled} onChange={(e) => update(s.id, { enabled: e.target.checked })} />
              On
            </label>
          }>
            <p className="text-sm text-muted">{KIND[s.kind].desc}</p>
            <label className="label mt-4" htmlFor={`f-${s.id}`}>Frequency</label>
            <select id={`f-${s.id}`} className="input" value={s.interval_hours} onChange={(e) => update(s.id, { interval_hours: Number(e.target.value) })}>
              {OPTIONS.map((h) => (
                <option key={h} value={h} disabled={s.kind === "rescan" && h < min}>
                  {label(h)}{s.kind === "rescan" && h < min ? " (not available)" : ""}
                </option>
              ))}
            </select>
            <dl className="mt-4 space-y-1 text-xs text-muted">
              <div className="flex justify-between"><dt>Next run</dt><dd>{s.enabled ? relative(s.next_run_at) : "Paused"}</dd></div>
              <div className="flex justify-between"><dt>Last run</dt><dd>{fmtDate(s.last_run_at, true)}</dd></div>
            </dl>
            <Button size="sm" variant="secondary" className="mt-4 w-full" onClick={() => runNow(s)} loading={busy === s.id}>Run now</Button>
          </Card>
        ))}
      </div>
    </>
  );
}
