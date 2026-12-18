"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { Alert, Button, Field, Modal } from "./ui";

const TYPES: [string, string][] = [
  ["full_name", "Name"],
  ["email", "Email"],
  ["phone", "Phone"],
  ["address", "Home address"],
  ["location", "City or area"],
  ["date_of_birth", "Date of birth"],
  ["photo", "Photo"],
  ["relatives", "Relatives"],
  ["employer", "Employer"],
  ["username", "Username"],
  ["other", "Something else"],
];

/** Lets a user add a page they found themselves, so it gets the same removal and re-check workflow as scan results. */
export function AddPageButton({ profileId }: { profileId?: string }) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [url, setUrl] = useState("");
  const [title, setTitle] = useState("");
  const [types, setTypes] = useState<string[]>(["full_name"]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const toggle = (t: string) => setTypes((cur) => (cur.includes(t) ? cur.filter((x) => x !== t) : [...cur, t]));

  async function save() {
    if (!profileId) return;
    setBusy(true);
    setErr(null);
    try {
      const r = await api("/findings/manual", { body: { profile_id: profileId, url: url.trim(), title: title.trim() || null, exposed_types: types } });
      setOpen(false);
      router.push(`/app/footprint/${r.data.id}`);
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Button variant="secondary" onClick={() => setOpen(true)} disabled={!profileId}>
        Add a page
      </Button>
      <Modal
        open={open}
        onClose={() => setOpen(false)}
        title="Add a page you found"
        footer={
          <>
            <Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
            <Button onClick={save} loading={busy} disabled={url.trim().length < 10 || types.length === 0}>Add page</Button>
          </>
        }
      >
        <p className="mb-4 text-sm text-ink-soft">
          Found yourself on a website our scan missed? Add it here. We&apos;ll help you request removal and re-check the page later to see if it&apos;s gone.
        </p>
        {err && <Alert tone="danger" className="mb-3">{err}</Alert>}
        <div className="space-y-4">
          <Field label="Page address" id="add-url" hint="Copy it from your browser, starting with https://">
            <input id="add-url" type="url" inputMode="url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://" className="input" />
          </Field>
          <Field label="What is the page? (optional)" id="add-title">
            <input id="add-title" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={300} placeholder="e.g. My profile on a people-search site" className="input" />
          </Field>
          <fieldset>
            <legend className="mb-2 text-sm font-medium">What does it show about you?</legend>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {TYPES.map(([k, l]) => (
                <label key={k} className="flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={types.includes(k)} onChange={() => toggle(k)} />
                  {l}
                </label>
              ))}
            </div>
          </fieldset>
        </div>
      </Modal>
    </>
  );
}
