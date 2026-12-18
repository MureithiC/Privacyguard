"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Alert, Button, Card, Field, Modal, PageHeader } from "@/components/ui";
import { api, errorMessage } from "@/lib/api";
import { COUNTRIES } from "@/lib/countries";
import { useSession } from "@/lib/hooks";

export default function PrivacyPage() {
  const router = useRouter();
  const { me, refresh } = useSession();
  const [prefs, setPrefs] = useState(me?.notification_prefs ?? {});
  const [form, setForm] = useState({ display_name: me?.display_name ?? "", country: me?.country ?? "", timezone: me?.timezone ?? "UTC" });
  const [msg, setMsg] = useState<{ tone: "ok" | "danger"; text: string } | null>(null);
  const [delOpen, setDelOpen] = useState(false);
  const [pw, setPw] = useState("");
  const [typed, setTyped] = useState("");
  const [delErr, setDelErr] = useState<string | null>(null);
  const zones = typeof Intl.supportedValuesOf === "function" ? Intl.supportedValuesOf("timeZone") : ["UTC"];

  async function save() {
    setMsg(null);
    try {
      await api("/settings", { method: "PATCH", body: { ...form, country: form.country || null, notification_prefs: prefs } });
      await refresh();
      setMsg({ tone: "ok", text: "Settings saved." });
    } catch (e) {
      setMsg({ tone: "danger", text: errorMessage(e) });
    }
  }

  async function exportData() {
    const r = await api("/settings/export");
    const blob = new Blob([JSON.stringify(r.data, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `privacyguard-export-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    URL.revokeObjectURL(a.href);
  }

  async function del() {
    setDelErr(null);
    try {
      await api("/account", { method: "DELETE", body: { password: pw, confirm: typed } });
      router.replace("/?deleted=1");
    } catch (e) {
      setDelErr(errorMessage(e));
    }
  }

  return (
    <>
      <PageHeader title="Privacy Settings" description="Control your preferences and your data. You can download or delete everything at any time." />
      {msg && <Alert tone={msg.tone} className="mb-4">{msg.text}</Alert>}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Preferences">
          <div className="space-y-3">
            <Field id="dn" label="Display name"><input id="dn" className="input" value={form.display_name} onChange={(e) => setForm({ ...form, display_name: e.target.value })} /></Field>
            <Field id="cty" label="Country of residence">
              <select id="cty" className="input" value={form.country} onChange={(e) => setForm({ ...form, country: e.target.value })}>
                <option value="">Select…</option>
                {COUNTRIES.map(([c, n]) => <option key={c} value={c}>{n}</option>)}
              </select>
            </Field>
            <Field id="tz" label="Time zone">
              <select id="tz" className="input" value={form.timezone} onChange={(e) => setForm({ ...form, timezone: e.target.value })}>
                {zones.map((z) => <option key={z} value={z}>{z}</option>)}
              </select>
            </Field>
            <Field id="lang" label="Language"><select id="lang" className="input" disabled value="en"><option value="en">English</option></select></Field>
          </div>
        </Card>
        <Card title="Notifications">
          <div className="space-y-3">
            {[["in_app", "In-app notifications"], ["email", "Email alerts (medium severity and above)"], ["push", "Push notifications (mobile app, coming soon)"]].map(([k, l]) => (
              <label key={k} className="flex items-center gap-3 text-sm">
                <input type="checkbox" className="h-4 w-4 accent-brand-600" disabled={k === "push"} checked={!!(prefs as any)[k]} onChange={(e) => setPrefs({ ...prefs, [k]: e.target.checked })} />
                {l}
              </label>
            ))}
          </div>
          <Button className="mt-5" onClick={save}>Save settings</Button>
        </Card>
        <Card title="Download your data">
          <p className="text-sm text-muted">A JSON file with your account, identifiers, findings, requests, breaches, alerts and consent records.</p>
          <Button variant="secondary" className="mt-4" onClick={exportData}>Download my data</Button>
        </Card>
        <Card title="Delete your account">
          <p className="text-sm text-muted">Your identifiers are erased immediately. Everything else is permanently deleted after 30 days. Requests already sent to organisations can&apos;t be recalled.</p>
          <Button variant="danger" className="mt-4" onClick={() => setDelOpen(true)}>Delete account</Button>
        </Card>
      </div>
      <Modal open={delOpen} onClose={() => setDelOpen(false)} title="Delete your account" footer={<><Button variant="secondary" onClick={() => setDelOpen(false)}>Cancel</Button><Button variant="danger" disabled={typed !== "DELETE" || !pw} onClick={del}>Delete permanently</Button></>}>
        <div className="space-y-3">
          <Field id="dpw" label="Password"><input id="dpw" type="password" autoComplete="current-password" className="input" value={pw} onChange={(e) => setPw(e.target.value)} /></Field>
          <Field id="dtype" label='Type "DELETE" to confirm'><input id="dtype" className="input" value={typed} onChange={(e) => setTyped(e.target.value)} /></Field>
          {delErr && <Alert tone="danger">{delErr}</Alert>}
        </div>
      </Modal>
    </>
  );
}
