"use client";

import { Credits } from "@/components/credits";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { Badge, Logo, Spinner, cx } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { SessionContext, type Me } from "@/lib/hooks";

const NAV: { href: string; label: string; icon: string; section?: string }[] = [
  { href: "/app", label: "Overview", icon: "M3 12l9-8 9 8M5 10v10h5v-6h4v6h5V10" },
  { href: "/app/identity", label: "My Identity", icon: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm-7 9a7 7 0 0 1 14 0" },
  { href: "/app/footprint", label: "Digital Footprint", icon: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14Zm10 17-4.35-4.35", section: "Find & remove" },
  { href: "/app/brokers", label: "Data Brokers", icon: "M4 7h16M4 12h16M4 17h10M18 15l2 2-2 2" },
  { href: "/app/news", label: "News & Mentions", icon: "M4 5h13v14H6a2 2 0 0 1-2-2V5Zm13 4h3v8a2 2 0 0 1-2 2M8 9h5M8 13h5" },
  { href: "/app/requests", label: "Removal Requests", icon: "M4 4h16v12H5.2L4 17.5V4Zm4 5h8M8 12h5" },
  { href: "/app/breaches", label: "Breach Monitoring", icon: "M12 3 4.5 6v5.5c0 4.6 3.1 8.3 7.5 9.5 4.4-1.2 7.5-4.9 7.5-9.5V6L12 3Zm0 6v4m0 3h.01", section: "Protect" },
  { href: "/app/alerts", label: "Security Alerts", icon: "M6 8a6 6 0 1 1 12 0c0 7 3 9 3 9H3s3-2 3-9m4.3 13a2 2 0 0 0 3.4 0" },
  { href: "/app/monitoring", label: "Monitoring Settings", icon: "M12 8v4l3 3m6-3a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z" },
  { href: "/app/privacy", label: "Privacy Settings", icon: "M12 15v2m-6 4h12a2 2 0 0 0 2-2v-6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v6a2 2 0 0 0 2 2Zm10-10V7a4 4 0 0 0-8 0v4", section: "Account" },
  { href: "/app/security", label: "Account Security", icon: "M15 7a2 2 0 0 1 2 2m4 0a6 6 0 0 1-7.7 5.7L11 17H9v2H7v2H4a1 1 0 0 1-1-1v-2.6a1 1 0 0 1 .3-.7l6-6A6 6 0 1 1 21 9Z" },
  { href: "/app/billing", label: "Plan", icon: "M3 10h18M7 15h1m4 0h1m-7 4h12a3 3 0 0 0 3-3V8a3 3 0 0 0-3-3H6a3 3 0 0 0-3 3v8a3 3 0 0 0 3 3Z" },
];

function Icon({ d }: { d: string }) {
  return (
    <svg className="h-[18px] w-[18px] flex-none" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={d} />
    </svg>
  );
}

export default function AppLayout({ children }: { children: ReactNode }) {
  const router = useRouter();
  const path = usePathname();
  const [me, setMe] = useState<Me | null>(null);
  const [demo, setDemo] = useState(false);
  const [unread, setUnread] = useState(0);
  const [open, setOpen] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const r = await api<{ user: Me }>("/auth/me");
      setMe(r.data.user);
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) router.replace(`/login?next=${encodeURIComponent(path)}`);
    }
  }, [router, path]);

  useEffect(() => {
    refresh();
    api("/meta").then((r) => setDemo(r.data.search_providers.some((p: any) => p.demo) || !!r.data.breach_provider?.demo)).catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => {
    setOpen(false);
    api<any[]>("/notifications", { query: { unread: true } }).then((r) => setUnread(r.data.length)).catch(() => {});
  }, [path]);

  async function logout() {
    await api("/auth/logout", { body: {} }).catch(() => {});
    router.replace("/");
  }

  if (!me) {
    return (
      <div className="grid min-h-dvh place-items-center text-brand-600">
        <Spinner className="h-8 w-8" />
        <span className="sr-only">Loading</span>
      </div>
    );
  }

  const isActive = (href: string) => (href === "/app" ? path === "/app" : path.startsWith(href));

  return (
    <SessionContext.Provider value={{ me, refresh, demo }}>
      <div className="min-h-dvh lg:grid lg:grid-cols-[260px_1fr]">
        <aside className={cx("fixed inset-y-0 left-0 z-40 w-[260px] border-r border-line bg-white transition-transform lg:static lg:translate-x-0", open ? "translate-x-0" : "-translate-x-full")}>
          <div className="flex h-16 items-center px-5">
            <Link href="/app">
              <Logo />
            </Link>
          </div>
          <nav className="h-[calc(100dvh-4rem)] overflow-y-auto px-3 pb-6" aria-label="App">
            {NAV.map((n) => (
              <div key={n.href}>
                {n.section && <p className="mb-1 mt-5 px-3 text-[11px] font-semibold uppercase tracking-wider text-muted">{n.section}</p>}
                <Link
                  href={n.href}
                  aria-current={isActive(n.href) ? "page" : undefined}
                  className={cx(
                    "flex items-center gap-3 rounded-lg px-3 py-2 text-sm",
                    isActive(n.href) ? "bg-brand-50 font-semibold text-brand-700" : "text-ink-soft hover:bg-canvas hover:text-ink",
                  )}
                >
                  <Icon d={n.icon} />
                  {n.label}
                  {n.href === "/app/alerts" && unread > 0 && <span className="ml-auto rounded-full bg-danger-700 px-1.5 text-[11px] font-semibold text-white">{unread}</span>}
                </Link>
              </div>
            ))}
          </nav>
        </aside>
        {open && <div className="fixed inset-0 z-30 bg-ink/30 lg:hidden" onClick={() => setOpen(false)} aria-hidden="true" />}

        <div className="min-w-0">
          <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-line bg-white/90 px-4 backdrop-blur sm:px-6">
            <button className="rounded-lg p-2 hover:bg-canvas lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu">
              <Icon d="M4 6h16M4 12h16M4 18h16" />
            </button>
            {demo && (
              <Badge tone="warn" className="hidden sm:inline-flex">
                Demo providers active: results are synthetic
              </Badge>
            )}
            <div className="ml-auto flex items-center gap-3">
              <Badge tone="brand" className="capitalize">
                {me.plan_code} plan
              </Badge>
              <span className="hidden text-sm text-muted md:inline">{me.email}</span>
              <button onClick={logout} className="rounded-lg px-3 py-1.5 text-sm font-medium text-ink-soft hover:bg-canvas">
                Sign out
              </button>
            </div>
          </header>
          {!me.email_verified && (
            <div className="border-b border-warn-700/15 bg-warn-50 px-4 py-2.5 text-sm text-warn-700 sm:px-6">
              Verify your email to unlock full results and removal requests.{" "}
              <Link href="/app/identity" className="font-semibold underline">
                Verify now
              </Link>
            </div>
          )}
          <main id="main" className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
            {children}
            <Credits className="mt-10 border-t border-line pt-4 text-xs text-muted" />
          </main>
        </div>
      </div>
    </SessionContext.Provider>
  );
}
