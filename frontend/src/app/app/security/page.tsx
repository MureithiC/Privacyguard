"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Alert, Badge, Button, Card, Field, PageHeader } from "@/components/ui";
import { api, errorMessage } from "@/lib/api";
import { useSession } from "@/lib/hooks";

export default function SecurityPage() {
  const router = useRouter();
  const { me, refresh } = useSession();
  const [setup, setSetup] = useState<{ secret: string; otpauth_uri: string } | null>(null);
  const [code, setCode] = useState("");
  const [disable, setDisable] = useState({ password: "", code: "" });
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const [msg, setMsg] = useState<{ tone: "ok" | "danger"; text: string } | null>(null);

  async function run(fn: () => Promise<any>, ok: string) {
    setMsg(null);
    try {
      await fn();
      setMsg({ tone: "ok", text: ok });
      await refresh();
    } catch (e) {
      setMsg({ tone: "danger", text: errorMessage(e) });
    }
  }

  return (
    <>
      <PageHeader title="Account Security" description="Protect the account that protects your identity." />
      {msg && <Alert tone={msg.tone} className="mb-4">{msg.text}</Alert>}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Two-step sign-in (TOTP)" action={me?.mfa_enabled ? <Badge tone="ok">On</Badge> : <Badge tone="warn">Off</Badge>}>
          {me?.mfa_enabled ? (
            <div className="space-y-3">
              <p className="text-sm text-muted">To turn it off, enter your password and a current code.</p>
              <Field id="dpw" label="Password"><input id="dpw" type="password" className="input" value={disable.password} onChange={(e) => setDisable({ ...disable, password: e.target.value })} /></Field>
              <Field id="dcode" label="Code"><input id="dcode" inputMode="numeric" maxLength={6} className="input" value={disable.code} onChange={(e) => setDisable({ ...disable, code: e.target.value })} /></Field>
              <Button variant="secondary" onClick={() => run(() => api("/auth/mfa/disable", { body: disable }), "Two-step sign-in turned off.")}>Turn off</Button>
            </div>
          ) : !setup ? (
            <div>
              <p className="text-sm text-muted">Use an authenticator app such as 1Password, Google Authenticator or Microsoft Authenticator.</p>
              <Button className="mt-4" onClick={async () => { try { setSetup((await api("/auth/mfa/setup", { body: {} })).data); } catch (e) { setMsg({ tone: "danger", text: errorMessage(e) }); } }}>Set up</Button>
            </div>
          ) : (
            <div className="space-y-3">
              <p className="text-sm">Add this key to your authenticator app, or open the setup link on your phone:</p>
              <code className="block break-all rounded-lg bg-canvas p-3 font-mono text-sm tracking-wider">{setup.secret.match(/.{1,4}/g)?.join(" ")}</code>
              <a className="link text-sm" href={setup.otpauth_uri}>Open in authenticator app</a>
              <Field id="code" label="Enter the 6-digit code it shows"><input id="code" inputMode="numeric" maxLength={6} className="input" value={code} onChange={(e) => setCode(e.target.value)} /></Field>
              <Button onClick={() => run(async () => { await api("/auth/mfa/enable", { body: { code } }); setSetup(null); }, "Two-step sign-in is on.")}>Turn on</Button>
            </div>
          )}
        </Card>
        <Card title="Change password">
          <div className="space-y-3">
            <Field id="cur" label="Current password"><input id="cur" type="password" autoComplete="current-password" className="input" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} /></Field>
            <Field id="new" label="New password" hint="At least 12 characters. Other devices will be signed out."><input id="new" type="password" autoComplete="new-password" className="input" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} /></Field>
            <Button onClick={() => run(async () => { await api("/auth/password", { body: pw }); setPw({ current_password: "", new_password: "" }); }, "Password changed. Other sessions were signed out.")}>Change password</Button>
          </div>
        </Card>
        <Card title="Sessions">
          <p className="text-sm text-muted">Signed in somewhere you don&apos;t recognise? Sign out everywhere, then change your password.</p>
          <Button variant="secondary" className="mt-4" onClick={async () => { await api("/auth/logout-all", { body: {} }); router.replace("/login"); }}>Sign out of all devices</Button>
        </Card>
        <Card title="Account email">
          <p className="text-sm">{me?.email}</p>
          <p className="mt-1">{me?.email_verified ? <Badge tone="ok">Verified</Badge> : <Badge tone="warn">Not verified</Badge>}</p>
        </Card>
      </div>
    </>
  );
}
