"use client";

import Link from "next/link";
import { use, useEffect, useState } from "react";
import { Alert, Badge, Button, Card, DemoBadge, Field, Modal, PageHeader, Spinner } from "@/components/ui";
import { api, errorMessage } from "@/lib/api";
import { REQUEST_TYPE_LABEL, STATUS_LABEL, fmtDate, humanize, requestTone } from "@/lib/format";
import { useResource } from "@/lib/hooks";

const RECORDABLE: [string, string][] = [
  ["acknowledged", "They acknowledged it"],
  ["verification_required", "They asked me to verify my identity"],
  ["under_review", "They're reviewing it"],
  ["approved", "They agreed to remove it"],
  ["partially_fulfilled", "They removed only part of it"],
  ["rejected", "They refused"],
  ["removal_verified", "I've checked: it's gone"],
  ["escalation_required", "I want to escalate"],
];

export default function RequestDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { data: r, loading, error, reload } = useResource<any>(`/removal-requests/${id}`);
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ tone: "ok" | "danger"; text: string } | null>(null);
  const [approveOpen, setApproveOpen] = useState(false);
  const [agree, setAgree] = useState(false);
  const [recordOpen, setRecordOpen] = useState(false);
  const [recStatus, setRecStatus] = useState("acknowledged");
  const [recNote, setRecNote] = useState("");

  useEffect(() => {
    if (r && !dirty) {
      setSubject(r.subject);
      setBody(r.body);
    }
  }, [r, dirty]);

  if (loading && !r) return <Spinner />;
  if (error) return <Alert tone="danger">{error}</Alert>;
  if (!r) return null;

  const editable = ["draft", "awaiting_approval", "ready_to_submit"].includes(r.status);
  const legal = r.legal_basis ?? {};
  const primary = legal.applicable?.[0];

  async function run(label: string, fn: () => Promise<any>, ok?: string) {
    setBusy(label);
    setMsg(null);
    try {
      await fn();
      if (ok) setMsg({ tone: "ok", text: ok });
      await reload();
    } catch (e) {
      setMsg({ tone: "danger", text: errorMessage(e) });
      await reload();
    } finally {
      setBusy(null);
    }
  }

  const save = () => run("save", async () => { await api(`/removal-requests/${id}`, { method: "PATCH", body: { subject, body } }); setDirty(false); }, "Changes saved.");
  const approve = () => run("approve", async () => { await api(`/removal-requests/${id}/approve`, { body: { confirm: true } }); setApproveOpen(false); setAgree(false); }, "Approved. You can now send it.");
  // A fresh idempotency key per click-intent: a double click or a retry after a network error can't send twice.
  const submit = (manual = false) =>
    run("submit", () => api(`/removal-requests/${id}/submit`, { body: { manual_confirmation: manual }, headers: { "Idempotency-Key": `${id}:${r.approved_at}` } }), manual ? "Marked as sent. We'll track the deadline." : "Request sent.");

  return (
    <>
      <Link href="/app/requests" className="link text-sm">
        ← All requests
      </Link>
      <div className="mt-3">
        <PageHeader
          title={`${REQUEST_TYPE_LABEL[r.request_type]}: ${r.organisation?.name ?? r.finding?.domain}`}
          description={<span className="break-all">{r.finding?.url}</span>}
          actions={<Badge tone={requestTone(r.status)} className="text-sm">{STATUS_LABEL[r.status]}</Badge>}
        />
      </div>
      {r.finding?.is_demo && (
        <Alert tone="warn" className="mb-4" title="Demo organisation">
          This request is addressed to a fictional organisation on a reserved .example domain. Nothing reaches a real company.
        </Alert>
      )}
      {msg && <Alert tone={msg.tone} className="mb-4">{msg.text}</Alert>}

      <Stepper status={r.status} />

      <div className="mt-6 grid gap-6 lg:grid-cols-[1.6fr_1fr]">
        <div className="space-y-6">
          <Card
            title={editable ? "Review and edit your request" : "Your request"}
            action={r.channel === "email" ? <span className="text-xs text-muted">To: {r.recipient}</span> : <Badge>You send this one</Badge>}
          >
            <div className="space-y-3">
              <Field id="subject" label="Subject">
                <input id="subject" className="input" readOnly={!editable} value={subject} onChange={(e) => { setSubject(e.target.value); setDirty(true); }} />
              </Field>
              <Field id="body" label="Message">
                <textarea id="body" className="input min-h-[22rem] font-mono text-[13px] leading-relaxed" readOnly={!editable} value={body} onChange={(e) => { setBody(e.target.value); setDirty(true); }} />
              </Field>
              {editable && (
                <div className="flex flex-wrap items-center gap-2">
                  {dirty && <Button variant="secondary" onClick={save} loading={busy === "save"}>Save changes</Button>}
                  {r.status === "awaiting_approval" && !dirty && (
                    <Button onClick={() => setApproveOpen(true)}>Approve request</Button>
                  )}
                  {r.status === "ready_to_submit" && !dirty && r.channel === "email" && (
                    <Button onClick={() => submit(false)} loading={busy === "submit"}>Send request now</Button>
                  )}
                  {r.status === "ready_to_submit" && !dirty && r.channel !== "email" && (
                    <>
                      <Button variant="secondary" onClick={() => navigator.clipboard?.writeText(`${subject}\n\n${body}`)}>Copy text</Button>
                      <Button onClick={() => submit(true)} loading={busy === "submit"}>I have sent it</Button>
                    </>
                  )}
                  {dirty && r.status === "ready_to_submit" && <span className="text-xs text-warn-700">Saving changes means you&apos;ll need to approve again.</span>}
                </div>
              )}
            </div>
          </Card>

          {r.manual_guidance && editable && (
            <Card title="How to send this request">
              <ol className="list-decimal space-y-2 pl-5 text-sm text-ink-soft">
                {r.manual_guidance.map((g: string) => <li key={g}>{g}</li>)}
              </ol>
            </Card>
          )}

          <Card title="Timeline">
            <ol className="relative space-y-4 border-l border-line pl-5">
              {r.events?.map((e: any) => (
                <li key={e.id} className="relative">
                  <span className="absolute -left-[25px] top-1 h-2.5 w-2.5 rounded-full bg-brand-600 ring-4 ring-white" />
                  <p className="text-sm font-medium">{e.to_status ? STATUS_LABEL[e.to_status] ?? humanize(e.to_status) : humanize(e.event_type)}</p>
                  {e.note && <p className="text-sm text-muted">{e.note}</p>}
                  <p className="text-xs text-muted">{fmtDate(e.created_at, true)} · {e.actor}</p>
                </li>
              ))}
            </ol>
          </Card>
        </div>

        <div className="space-y-6">
          <Card title="Legal basis">
            {primary ? (
              <div className="space-y-3 text-sm">
                {legal.applicable.map((a: any) => (
                  <div key={a.code} className="rounded-lg border border-line p-3">
                    <div className="flex items-center justify-between gap-2">
                      <p className="font-medium">{a.code.replace("_", " ")}</p>
                      <Badge tone={a.status === "likely" ? "ok" : "warn"}>{a.status === "likely" ? "Likely applies" : "May apply"}</Badge>
                    </div>
                    {a.article && <p className="mt-1 text-xs text-muted">{a.article}</p>}
                    <ul className="mt-2 list-disc pl-4 text-xs text-ink-soft">{a.scope_reasons.map((s: string) => <li key={s}>{s}</li>)}</ul>
                    {a.exemptions_flagged?.length > 0 && <p className="mt-2 text-xs text-warn-700">Possible exemption: {a.exemptions_flagged[0]}</p>}
                    <p className="mt-2 text-xs text-muted">Deadline: {a.deadline_text}</p>
                    <p className="mt-1 text-xs">Regulator: <a className="link" href={a.authority.url} target="_blank" rel="noreferrer">{a.authority.name}</a></p>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-muted">We couldn&apos;t identify a privacy law that clearly applies, so the request relies on the organisation&apos;s own policy and good practice.</p>
            )}
            <p className="mt-3 text-xs text-muted">{legal.disclaimer}</p>
          </Card>

          <Card title="Tracking">
            <dl className="space-y-2 text-sm">
              <div className="flex justify-between"><dt className="text-muted">Approved</dt><dd>{fmtDate(r.approved_at, true)}</dd></div>
              <div className="flex justify-between"><dt className="text-muted">Sent</dt><dd>{fmtDate(r.submitted_at, true)}</dd></div>
              <div className="flex justify-between"><dt className="text-muted">Response due</dt><dd>{fmtDate(r.due_at)}</dd></div>
              <div className="flex justify-between"><dt className="text-muted">Follow-ups</dt><dd>{r.follow_up_count}</dd></div>
              {r.submission_evidence?.message_id && <div><dt className="text-muted">Message ID</dt><dd className="break-all font-mono text-xs">{r.submission_evidence.message_id}</dd></div>}
            </dl>
            {!editable && r.status !== "closed" && (
              <div className="mt-4 flex flex-wrap gap-2">
                <Button size="sm" variant="secondary" onClick={() => setRecordOpen(true)}>Record a response</Button>
                {["no_response", "submitted", "delivered", "acknowledged"].includes(r.status) && r.due_at && new Date(r.due_at) < new Date() && (
                  <Button size="sm" onClick={() => run("fu", () => api(`/removal-requests/${id}/follow-up`, { body: { confirm: true } }), "Follow-up sent.")} loading={busy === "fu"}>Send follow-up</Button>
                )}
              </div>
            )}
            {r.status !== "closed" && r.status !== "removal_verified" && (
              <button className="mt-4 text-xs text-muted underline hover:text-danger-700" onClick={() => confirm("Withdraw this request? This can't be undone.") && run("w", () => api(`/removal-requests/${id}/withdraw`, { body: {} }), "Request withdrawn.")}>
                Withdraw request
              </button>
            )}
          </Card>
        </div>
      </div>

      <Modal
        open={approveOpen}
        onClose={() => setApproveOpen(false)}
        title="Approve this request"
        footer={<><Button variant="secondary" onClick={() => setApproveOpen(false)}>Cancel</Button><Button disabled={!agree} onClick={approve} loading={busy === "approve"}>Approve</Button></>}
      >
        <p className="text-sm text-ink-soft">
          {r.channel === "email" ? <>PrivacyGuard will send the exact text you reviewed to <strong>{r.recipient}</strong>, on your behalf, with replies going to your verified email.</> : <>You&apos;ll send this request yourself through the organisation&apos;s official channel.</>}
        </p>
        <label className="mt-4 flex items-start gap-2 text-sm">
          <input type="checkbox" className="mt-1 h-4 w-4 accent-brand-600" checked={agree} onChange={(e) => setAgree(e.target.checked)} />
          <span>I confirm this information is about me (or someone I&apos;m authorised to act for), the request is accurate, and I authorise PrivacyGuard to send it.</span>
        </label>
        {demoNote(r)}
      </Modal>

      <Modal
        open={recordOpen}
        onClose={() => setRecordOpen(false)}
        title="Record the organisation's response"
        footer={<><Button variant="secondary" onClick={() => setRecordOpen(false)}>Cancel</Button><Button onClick={() => run("rec", async () => { await api(`/removal-requests/${id}/status`, { body: { status: recStatus, note: recNote || null } }); setRecordOpen(false); setRecNote(""); }, "Status updated.")}>Save</Button></>}
      >
        <div className="space-y-3">
          <div className="space-y-2">
            {RECORDABLE.map(([k, l]) => (
              <label key={k} className="flex items-center gap-3 rounded-lg border border-line px-3 py-2 text-sm has-[:checked]:border-brand-600 has-[:checked]:bg-brand-50">
                <input type="radio" name="rec" checked={recStatus === k} onChange={() => setRecStatus(k)} className="accent-brand-600" />
                {l}
              </label>
            ))}
          </div>
          <Field id="recnote" label="Notes (optional)"><textarea id="recnote" className="input" value={recNote} onChange={(e) => setRecNote(e.target.value)} /></Field>
        </div>
      </Modal>
    </>
  );
}

function demoNote(r: any) {
  return r.finding?.is_demo ? <p className="mt-3 text-xs text-muted"><DemoBadge /> The recipient is fictional; no real email is delivered.</p> : null;
}

const STEPS = [
  ["Review", ["draft", "awaiting_approval"]],
  ["Approved", ["ready_to_submit"]],
  ["Sent", ["submitted", "delivered", "no_response", "escalation_required"]],
  ["Response", ["acknowledged", "verification_required", "under_review", "approved", "rejected", "partially_fulfilled"]],
  ["Verified", ["removal_verified", "closed"]],
] as const;

function Stepper({ status }: { status: string }) {
  const idx = STEPS.findIndex(([, s]) => (s as readonly string[]).includes(status));
  return (
    <ol className="grid grid-cols-5 gap-2" aria-label="Progress">
      {STEPS.map(([label], i) => (
        <li key={label} className="text-center">
          <div className={`h-1.5 rounded-full ${i <= idx ? "bg-brand-600" : "bg-line"}`} />
          <span className={`mt-1.5 block text-xs ${i === idx ? "font-semibold text-brand-700" : "text-muted"}`} aria-current={i === idx ? "step" : undefined}>
            {label}
          </span>
        </li>
      ))}
    </ol>
  );
}
