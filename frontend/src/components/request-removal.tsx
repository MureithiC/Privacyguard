"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { ApiError, api, errorMessage } from "@/lib/api";
import { REQUEST_TYPE_LABEL } from "@/lib/format";
import { Alert, Button, Modal } from "./ui";

/** The "Request Removal" button shown beside every eligible finding (Module D, step 1). */
export function RequestRemovalButton({ finding, onChanged, size = "sm" }: { finding: any; onChanged?: () => void; size?: "sm" | "md" }) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [type, setType] = useState<string>("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<{ text: string; href?: string } | null>(null);
  const types: string[] = finding.eligibility?.suggested_types ?? [];
  const needsConfirm = finding.status === "new" || finding.status === "modified" || finding.status === "reappeared";
  const existing = finding.status === "removal_requested";

  if (finding.status === "rejected" || !finding.eligibility?.eligible || types.length === 0) return null;

  async function go() {
    setBusy(true);
    setErr(null);
    try {
      if (needsConfirm) await api(`/findings/${finding.id}/confirm`, { body: {} });
      const r = await api("/removal-requests", { body: { finding_id: finding.id, request_type: type || types[0] } });
      router.push(`/app/requests/${r.data.id}`);
    } catch (e) {
      if (e instanceof ApiError && e.code === "verify_email_first") setErr({ text: e.message, href: "/app/identity" });
      else if (e instanceof ApiError && e.code === "plan_limit") setErr({ text: e.message, href: "/app/billing" });
      else if (e instanceof ApiError && e.code === "duplicate_request") setErr({ text: e.message, href: `/app/requests/${(e.details as any)?.request_id}` });
      else setErr({ text: errorMessage(e) });
      onChanged?.();
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Button size={size} variant={existing ? "secondary" : "primary"} onClick={() => { setType(types[0]); setOpen(true); }}>
        {existing ? "Another request" : "Request removal"}
      </Button>
      <Modal
        open={open}
        onClose={() => setOpen(false)}
        title="Request removal"
        footer={
          <>
            <Button variant="secondary" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button onClick={go} loading={busy}>
              {needsConfirm ? "Yes, this is me. Draft the request" : "Draft the request"}
            </Button>
          </>
        }
      >
        <p className="text-sm">
          <span className="font-medium">{finding.site_name ?? finding.domain}</span>
          <span className="block truncate text-xs text-muted">{finding.source_url}</span>
        </p>
        {needsConfirm && (
          <Alert tone="warn" className="mt-4" title="Is this really about you?">
            Only request removal of information about yourself (or someone you&apos;re authorised to act for). Continuing confirms this match.
          </Alert>
        )}
        <fieldset className="mt-4">
          <legend className="mb-2 text-sm font-medium">What would you like them to do?</legend>
          <div className="space-y-2">
            {types.map((t) => (
              <label key={t} className="flex cursor-pointer items-center gap-3 rounded-lg border border-line px-3 py-2.5 text-sm has-[:checked]:border-brand-600 has-[:checked]:bg-brand-50">
                <input type="radio" name="rtype" value={t} checked={type === t} onChange={() => setType(t)} className="accent-brand-600" />
                {REQUEST_TYPE_LABEL[t] ?? t}
              </label>
            ))}
          </div>
        </fieldset>
        {finding.eligibility?.reason && <p className="mt-3 text-xs text-muted">{finding.eligibility.reason}</p>}
        <p className="mt-3 text-xs text-muted">Nothing is sent yet. You&apos;ll review and approve the exact text first.</p>
        {err && (
          <Alert tone="danger" className="mt-3">
            {err.text}{" "}
            {err.href && (
              <a className="font-semibold underline" href={err.href}>
                Fix this
              </a>
            )}
          </Alert>
        )}
      </Modal>
    </>
  );
}
