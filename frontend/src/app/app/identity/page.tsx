"use client";

import { useState } from "react";
import { Alert, Badge, Button, Card, DemoCodeNotice, EmptyState, Field, Modal, PageHeader, Spinner } from "@/components/ui";
import { api, errorMessage } from "@/lib/api";
import { COUNTRIES, REGIONS } from "@/lib/countries";
import { useProfiles, useSession } from "@/lib/hooks";

const TYPES: [string, string, string][] = [
  ["full_name", "Full legal name", "e.g. Amina Wanjiru Otieno"],
  ["alias", "Alias / nickname", ""],
  ["previous_name", "Previous name", "e.g. maiden name"],
  ["professional_name", "Professional name", ""],
  ["email", "Email address", "you@example.com"],
  ["phone", "Phone number", "+254 712 345 678"],
  ["username", "Username", "e.g. amina_o"],
  ["social_handle", "Social media handle", "@handle"],
  ["website", "Website", "https://"],
  ["address", "Previous or current address", "Street, city"],
  ["location", "City / town", "e.g. Nairobi"],
  ["employer", "Employer / company", ""],
];
const TYPE_LABEL = Object.fromEntries(TYPES.map(([k, l]) => [k, l]));

export default function IdentityPage() {
  const { me, refresh } = useSession();
  const { data: profiles, loading, error, reload } = useProfiles();
  const [pIdx, setPIdx] = useState(0);
  const [type, setType] = useState("full_name");
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ tone: "danger" | "ok"; text: string } | null>(null);
  const [verifying, setVerifying] = useState<any | null>(null);
  const [code, setCode] = useState("");
  const [demoCode, setDemoCode] = useState<string | null>(null);
  const [codeErr, setCodeErr] = useState<string | null>(null);
  const [newProfile, setNewProfile] = useState(false);

  if (loading && !profiles) return <Spinner />;
  if (error) return <Alert tone="danger">{error}</Alert>;
  const profile = profiles?.[pIdx];
  if (!profile) return <EmptyState title="No profile yet" />;

  async function add(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      await api("/identifiers", { body: { profile_id: profile.id, type, value } });
      setValue("");
      setMsg({ tone: "ok", text: `${TYPE_LABEL[type]} added.` });
      await reload();
    } catch (err) {
      setMsg({ tone: "danger", text: errorMessage(err) });
    } finally {
      setBusy(false);
    }
  }

  async function startVerify(i: any) {
    setVerifying(i);
    setCode("");
    setCodeErr(null);
    try {
      const r = await api(`/identifiers/${i.id}/send-code`, { body: {} });
      setDemoCode(r.data.demo_code ?? null);
    } catch (err) {
      setCodeErr(errorMessage(err));
    }
  }

  async function confirmVerify() {
    setCodeErr(null);
    try {
      await api(`/identifiers/${verifying.id}/verify`, { body: { code } });
      setVerifying(null);
      await Promise.all([reload(), refresh()]);
    } catch (err) {
      setCodeErr(errorMessage(err));
    }
  }

  async function remove(i: any) {
    if (!confirm(`Remove ${TYPE_LABEL[i.type]} "${i.display_hint}"? It will be permanently erased.`)) return;
    await api(`/identifiers/${i.id}`, { method: "DELETE" });
    await reload();
  }

  async function saveLocation(country: string, region: string) {
    await api(`/profiles/${profile.id}`, { method: "PATCH", body: { country: country || null, region: region || null } });
    await reload();
  }

  const grouped = TYPES.map(([t]) => [t, profile.identifiers.filter((i: any) => i.type === t)] as const).filter(([, l]) => l.length);

  return (
    <>
      <PageHeader
        title="My Identity"
        description="The details we search for. Emails and phone numbers must be verified before we use them. Everything here is encrypted."
        actions={
          <>
            {profiles!.length > 1 && (
              <select className="input w-auto" value={pIdx} onChange={(e) => setPIdx(Number(e.target.value))} aria-label="Profile">
                {profiles!.map((p, i) => (
                  <option key={p.id} value={i}>
                    {p.label}
                  </option>
                ))}
              </select>
            )}
            <Button variant="secondary" onClick={() => setNewProfile(true)}>
              Add a person
            </Button>
          </>
        }
      />

      {!me?.email_verified && (
        <Alert tone="warn" className="mb-6" title="Verify your account email">
          Click &quot;Verify&quot; next to your email below. We&apos;ll send you a 6-digit code.
        </Alert>
      )}

      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <Card title={`Identifiers for ${profile.label}`}>
          {grouped.length === 0 ? (
            <p className="text-sm text-muted">Add your name to get started.</p>
          ) : (
            <div className="space-y-5">
              {grouped.map(([t, list]) => (
                <div key={t}>
                  <p className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-muted">{TYPE_LABEL[t]}</p>
                  <ul className="divide-y divide-line rounded-lg border border-line">
                    {list.map((i: any) => (
                      <li key={i.id} className="flex flex-wrap items-center gap-3 px-3 py-2.5">
                        <span className="min-w-0 flex-1 truncate text-sm font-medium">{i.value}</span>
                        {i.verification_status === "verified" && <Badge tone="ok">Verified</Badge>}
                        {["unverified", "pending"].includes(i.verification_status) && <Badge tone="warn">Not verified</Badge>}
                        {i.verification_status === "self_declared" && <Badge>Self-declared</Badge>}
                        {["unverified", "pending"].includes(i.verification_status) && (
                          <Button size="sm" onClick={() => startVerify(i)}>
                            Verify
                          </Button>
                        )}
                        <Button size="sm" variant="ghost" onClick={() => remove(i)} aria-label={`Remove ${i.display_hint}`}>
                          Remove
                        </Button>
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          )}
        </Card>

        <div className="space-y-6">
          <Card title="Add an identifier">
            <form onSubmit={add} className="space-y-3">
              <Field id="type" label="Type">
                <select id="type" className="input" value={type} onChange={(e) => setType(e.target.value)}>
                  {TYPES.map(([k, l]) => (
                    <option key={k} value={k}>
                      {l}
                    </option>
                  ))}
                </select>
              </Field>
              <Field id="value" label="Value">
                <input id="value" required className="input" placeholder={TYPES.find((t) => t[0] === type)?.[2]} value={value} onChange={(e) => setValue(e.target.value)} />
              </Field>
              {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
              <Button type="submit" loading={busy} className="w-full">
                Add
              </Button>
              <p className="text-xs text-muted">We never ask for government ID numbers. Add only what you want us to look for.</p>
            </form>
          </Card>
          <Card title="Where this person lives">
            <LocationForm profile={profile} onSave={saveLocation} />
          </Card>
        </div>
      </div>

      <Modal
        open={!!verifying}
        onClose={() => setVerifying(null)}
        title={`Verify ${verifying?.type === "phone" ? "phone number" : "email"}`}
        footer={
          <>
            <Button variant="secondary" onClick={() => setVerifying(null)}>
              Cancel
            </Button>
            <Button onClick={confirmVerify} disabled={code.length !== 6}>
              Verify
            </Button>
          </>
        }
      >
        <p className="text-sm text-muted">
          We sent a 6-digit code to <strong className="text-ink">{verifying?.value}</strong>. It expires in 15 minutes.
        </p>
        {demoCode && <div className="mt-4"><DemoCodeNotice code={demoCode} /></div>}
        <div className="mt-4">
          <Field id="vcode" label="Code" error={codeErr}>
            <input id="vcode" inputMode="numeric" maxLength={6} autoComplete="one-time-code" className="input text-lg tracking-[0.4em]" value={code} onChange={(e) => setCode(e.target.value)} />
          </Field>
        </div>
        <button className="link mt-3 text-sm" onClick={() => verifying && startVerify(verifying)}>
          Send a new code
        </button>
      </Modal>

      <NewProfileModal open={newProfile} onClose={() => setNewProfile(false)} onCreated={async () => { setNewProfile(false); await reload(); }} />
    </>
  );
}

function LocationForm({ profile, onSave }: { profile: any; onSave: (c: string, r: string) => Promise<void> }) {
  const [country, setCountry] = useState(profile.country ?? "");
  const [region, setRegion] = useState(profile.region ?? "");
  const [saved, setSaved] = useState(false);
  return (
    <form
      className="space-y-3"
      onSubmit={async (e) => {
        e.preventDefault();
        await onSave(country, region.endsWith("OTHER") ? "" : region);
        setSaved(true);
      }}
    >
      <Field id="pcountry" label="Country" hint="Used to work out which privacy laws apply.">
        <select id="pcountry" className="input" value={country} onChange={(e) => { setCountry(e.target.value); setRegion(""); setSaved(false); }}>
          <option value="">Select…</option>
          {COUNTRIES.map(([c, n]) => (
            <option key={c} value={c}>{n}</option>
          ))}
        </select>
      </Field>
      {REGIONS[country] && (
        <Field id="pregion" label="State / province">
          <select id="pregion" className="input" value={region} onChange={(e) => { setRegion(e.target.value); setSaved(false); }}>
            <option value="">Select…</option>
            {REGIONS[country].map(([c, n]) => (
              <option key={c} value={c}>{n}</option>
            ))}
          </select>
        </Field>
      )}
      <Button type="submit" variant="secondary" className="w-full">
        {saved ? "Saved" : "Save"}
      </Button>
    </form>
  );
}

function NewProfileModal({ open, onClose, onCreated }: { open: boolean; onClose: () => void; onCreated: () => void }) {
  const [label, setLabel] = useState("");
  const [rel, setRel] = useState("child");
  const [authority, setAuthority] = useState("");
  const [err, setErr] = useState<string | null>(null);
  async function create() {
    setErr(null);
    try {
      await api("/profiles", { body: { label, relationship_to_owner: rel, authority_basis: authority || null } });
      onCreated();
    } catch (e) {
      setErr(errorMessage(e));
    }
  }
  return (
    <Modal open={open} onClose={onClose} title="Add a person you're authorised to protect" footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={create} disabled={!label}>Add person</Button></>}>
      <div className="space-y-3">
        <p className="text-sm text-muted">Family plans can protect up to 5 people. Only add people you have legal authority to act for, such as your children under 18 or someone who has given you written permission.</p>
        <Field id="plabel" label="Name for this profile"><input id="plabel" className="input" value={label} onChange={(e) => setLabel(e.target.value)} /></Field>
        <Field id="prel" label="Relationship">
          <select id="prel" className="input" value={rel} onChange={(e) => setRel(e.target.value)}>
            <option value="child">My child (minor)</option><option value="spouse">Spouse / partner</option><option value="parent">Parent</option><option value="other">Other</option>
          </select>
        </Field>
        <Field id="pauth" label="Your authority" hint="e.g. 'Parent and legal guardian' or 'Written consent dated 1 May 2026'"><input id="pauth" className="input" value={authority} onChange={(e) => setAuthority(e.target.value)} /></Field>
        {err && <Alert tone="danger">{err}</Alert>}
      </div>
    </Modal>
  );
}
