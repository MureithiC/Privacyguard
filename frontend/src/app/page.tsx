import Link from "next/link";
import { PublicShell } from "@/components/public-shell";
import { QuickCheck } from "@/components/quick-check";

const STEPS = [
  { n: "1", t: "Find", d: "We check breach databases and news, list the registered data brokers that may hold your data, and track pages you find yourself." },
  { n: "2", t: "Review", d: "You confirm which results are really you. A shared name alone is never treated as a match." },
  { n: "3", t: "Request removal", d: "One click drafts a request under the law that applies to you. You read it, approve it, and we send it." },
  { n: "4", t: "Track & verify", d: "We track deadlines, re-check the page, and only mark it removed when it's actually gone." },
  { n: "5", t: "Monitor", d: "We keep watching, and alert you if your data reappears or shows up in a new breach." },
];

const FREE_ITEMS = [
  "Quick checks without an account",
  "Full scans of breach databases and news",
  "Removal requests to registered data brokers and any site you find",
  "Deadline tracking, follow-ups and re-checks",
  "Breach alerts for up to 10 emails",
  "Up to 5 people you're authorised to act for",
];

const LAWS = ["GDPR (EU)", "UK GDPR", "Kenya DPA 2019", "CCPA/CPRA (California)", "LGPD (Brazil)", "PIPEDA & Québec Law 25", "Australia Privacy Act"];

export default function Home() {
  return (
    <PublicShell>
      <section className="relative overflow-hidden border-b border-line bg-white">
        <div className="mx-auto grid max-w-6xl gap-10 px-4 py-14 sm:px-6 lg:grid-cols-[1fr_1.15fr] lg:items-start lg:py-20">
          <div className="flex flex-col justify-center lg:sticky lg:top-24 lg:pt-8">
            <p className="mb-3 inline-flex w-fit items-center gap-2 rounded-full bg-brand-50 px-3 py-1 text-xs font-semibold text-brand-700">
              Free check · no sign-up
            </p>
            <h1 className="text-4xl font-semibold tracking-tight text-ink sm:text-5xl">Take your personal information back.</h1>
            <p className="mt-4 max-w-lg text-lg text-ink-soft">
              See where your name, email and phone number are exposed online and in data breaches. When you&apos;re ready to act, PrivacyGuard sends the removal requests and tracks them for you.
            </p>
            <ul className="mt-6 space-y-2 text-sm text-ink-soft">
              <li className="flex gap-2"><Check /> Check for free, without an account</li>
              <li className="flex gap-2"><Check /> Requests are only sent after you approve the exact text</li>
              <li className="flex gap-2"><Check /> Works across {LAWS.length} privacy laws, worldwide</li>
            </ul>
          </div>
          <div id="check" className="scroll-mt-24">
            <QuickCheck />
          </div>
        </div>
      </section>

      <section className="mx-auto max-w-6xl px-4 py-16 sm:px-6" aria-labelledby="how">
        <h2 id="how" className="text-2xl font-semibold tracking-tight">How PrivacyGuard works</h2>
        <ol className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          {STEPS.map((s) => (
            <li key={s.n} className="card p-5">
              <span className="grid h-8 w-8 place-items-center rounded-full bg-brand-600 text-sm font-semibold text-white">{s.n}</span>
              <p className="mt-3 font-semibold">{s.t}</p>
              <p className="mt-1 text-sm text-muted">{s.d}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="border-y border-line bg-white">
        <div className="mx-auto grid max-w-6xl gap-10 px-4 py-16 sm:px-6 lg:grid-cols-2">
          <div>
            <h2 className="text-2xl font-semibold tracking-tight">Honest about what the law allows</h2>
            <p className="mt-3 text-ink-soft">
              Your rights depend on where you live and who holds your data. Our rules engine checks which laws apply, cites the right articles and deadlines, and tells you plainly when a right doesn&apos;t apply. News and public-interest journalism are treated with care: we suggest correction or de-indexing rather than deletion.
            </p>
            <div className="mt-5 flex flex-wrap gap-2">
              {LAWS.map((l) => (
                <span key={l} className="rounded-full border border-line px-3 py-1 text-xs font-medium text-ink-soft">{l}</span>
              ))}
            </div>
          </div>
          <div className="card bg-canvas p-6">
            <p className="text-sm font-semibold">Our promises</p>
            <dl className="mt-4 space-y-4 text-sm">
              {[
                ["We never guess contacts", "Requests only go to privacy contacts verified on the organisation's own website. Otherwise we guide you to send it yourself."],
                ["Sent isn't the same as removed", "We re-check the page and only mark it removed when it's gone."],
                ["Your password never leaves your device", "Password checks use k-anonymity: only 5 characters of a hash are sent."],
                ["No guarantees we can't keep", "We can't force every site to delete data, and we'll tell you when the law is on your side and when it isn't."],
              ].map(([t, d]) => (
                <div key={t}>
                  <dt className="font-medium text-ink">{t}</dt>
                  <dd className="text-muted">{d}</dd>
                </div>
              ))}
            </dl>
          </div>
        </div>
      </section>

      <section id="pricing" className="mx-auto max-w-6xl scroll-mt-20 px-4 py-16 sm:px-6" aria-labelledby="pricing-h">
        <h2 id="pricing-h" className="text-2xl font-semibold tracking-tight">Free for everyone</h2>
        <p className="mt-2 max-w-2xl text-sm text-muted">
          No subscription, no card, no paid tier. Fair-use limits keep the free data sources we rely on available for everyone.
        </p>
        <div className="card mt-8 max-w-2xl p-6 ring-2 ring-brand-600">
          <p className="text-3xl font-semibold tabular-nums">$0</p>
          <ul className="mt-4 grid gap-2 text-sm text-ink-soft sm:grid-cols-2">
            {FREE_ITEMS.map((i) => (
              <li key={i} className="flex gap-2"><Check />{i}</li>
            ))}
          </ul>
          <Link href="/register" className="mt-6 inline-block rounded-lg bg-brand-600 px-4 py-2 text-center text-sm font-semibold text-white hover:bg-brand-700">
            Create a free account
          </Link>
        </div>
      </section>
    </PublicShell>
  );
}

function Check() {
  return (
    <svg className="mt-0.5 h-4 w-4 flex-none text-brand-600" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
      <path fillRule="evenodd" d="M16.7 5.3a1 1 0 0 1 0 1.4l-8 8a1 1 0 0 1-1.4 0l-4-4a1 1 0 1 1 1.4-1.4L8 12.6l7.3-7.3a1 1 0 0 1 1.4 0Z" clipRule="evenodd" />
    </svg>
  );
}
