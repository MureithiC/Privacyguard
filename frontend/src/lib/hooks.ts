"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, errorMessage } from "./api";

export type Me = {
  id: string;
  email: string;
  email_verified: boolean;
  display_name: string | null;
  country: string | null;
  region: string | null;
  locale: string;
  timezone: string;
  mfa_enabled: boolean;
  plan_code: string;
  role: string;
  notification_prefs: Record<string, boolean>;
};

export const SessionContext = createContext<{ me: Me | null; refresh: () => Promise<void>; demo: boolean }>({ me: null, refresh: async () => {}, demo: false });
export const useSession = () => useContext(SessionContext);

/** Load an API resource; returns data, meta, loading, error and a reload function. */
export function useResource<T = any>(path: string | null, query?: Record<string, unknown>) {
  const [state, setState] = useState<{ data: T | null; meta: any; loading: boolean; error: string | null }>({ data: null, meta: null, loading: !!path, error: null });
  const key = path ? path + JSON.stringify(query ?? {}) : null;
  const load = useCallback(async () => {
    if (!path) return;
    setState((s) => ({ ...s, loading: true, error: null }));
    try {
      const r = await api<T>(path, { query });
      setState({ data: r.data, meta: r.meta ?? r, loading: false, error: null });
    } catch (e) {
      setState((s) => ({ ...s, loading: false, error: errorMessage(e) }));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  useEffect(() => {
    load();
  }, [load]);
  return { ...state, reload: load };
}

export function useProfiles() {
  return useResource<any[]>("/profiles");
}

let metaPromise: Promise<any> | null = null;
/** Public service info (/meta): data sources in use, their credits, and whether everything is free. Fetched once per page load. */
export function useMeta() {
  const [meta, setMeta] = useState<any>(null);
  useEffect(() => {
    metaPromise ??= api("/meta").then((r) => r.data).catch(() => { metaPromise = null; return null; });
    metaPromise.then(setMeta);
  }, []);
  return meta;
}
