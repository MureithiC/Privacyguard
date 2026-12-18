import Link from "next/link";
import type { ReactNode } from "react";
import { Logo } from "./ui";

export function PublicHeader() {
  return (
    <header className="border-b border-line bg-white/90 backdrop-blur supports-[backdrop-filter]:bg-white/70">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6">
        <Link href="/" aria-label="PrivacyGuard home">
          <Logo />
        </Link>
        <nav className="flex items-center gap-1 text-sm" aria-label="Main">
          <Link href="/#check" className="hidden rounded-lg px-3 py-2 text-ink-soft hover:bg-canvas sm:block">
            Free check
          </Link>
          <Link href="/password-check" className="hidden rounded-lg px-3 py-2 text-ink-soft hover:bg-canvas sm:block">
            Password check
          </Link>
          <Link href="/#pricing" className="hidden rounded-lg px-3 py-2 text-ink-soft hover:bg-canvas md:block">
            Pricing
          </Link>
          <Link href="/login" className="rounded-lg px-3 py-2 font-medium text-ink hover:bg-canvas">
            Sign in
          </Link>
          <Link href="/register" className="rounded-lg bg-brand-600 px-3 py-2 font-semibold text-white hover:bg-brand-700">
            Get protected
          </Link>
        </nav>
      </div>
    </header>
  );
}

export function PublicFooter() {
  return (
    <footer className="border-t border-line bg-white">
      <div className="mx-auto grid max-w-6xl gap-6 px-4 py-10 text-sm text-muted sm:grid-cols-3 sm:px-6">
        <div>
          <Logo className="text-base" />
          <p className="mt-2 max-w-xs">Find, remove and monitor your personal information online. We never sell your data.</p>
        </div>
        <div>
          <p className="font-semibold text-ink">How we handle your data</p>
          <ul className="mt-2 space-y-1">
            <li>Free checks are never stored.</li>
            <li>Passwords are checked on your device.</li>
            <li>Your details are encrypted (AES-256).</li>
          </ul>
        </div>
        <div>
          <p className="font-semibold text-ink">Important</p>
          <p className="mt-2">
            PrivacyGuard is not a law firm and doesn't give legal advice. Sending a request doesn't guarantee removal. Breach data from{" "}
            <a className="link" href="https://haveibeenpwned.com" rel="noreferrer" target="_blank">
              Have I Been Pwned
            </a>
            .
          </p>
        </div>
      </div>
    </footer>
  );
}

export function PublicShell({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col">
      <PublicHeader />
      <main id="main" className="flex-1">
        {children}
      </main>
      <PublicFooter />
    </div>
  );
}
