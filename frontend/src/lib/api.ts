// Thin typed client for the PrivacyGuard API. Same-origin (/api is proxied), cookie-authenticated,
// with the double-submit CSRF token sent on every state-changing request.

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public details?: Record<string, unknown>,
  ) {
    super(message);
  }
}

function csrfToken(): string {
  if (typeof document === "undefined") return "";
  const m = document.cookie.match(/(?:^|;\s*)pg_csrf=([^;]+)/);
  return m ? decodeURIComponent(m[1]) : "";
}

type Opts = { method?: string; body?: unknown; headers?: Record<string, string>; query?: Record<string, unknown> };

export async function api<T = any>(path: string, opts: Opts = {}): Promise<{ data: T; meta?: any; [k: string]: any }> {
  const method = opts.method ?? (opts.body !== undefined ? "POST" : "GET");
  let url = `/api/v1${path}`;
  if (opts.query) {
    const qs = new URLSearchParams();
    for (const [k, v] of Object.entries(opts.query)) if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
    const s = qs.toString();
    if (s) url += `?${s}`;
  }
  const headers: Record<string, string> = { Accept: "application/json", ...(opts.headers ?? {}) };
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  if (method !== "GET") headers["X-CSRF-Token"] = csrfToken();
  const res = await fetch(url, {
    method,
    headers,
    credentials: "same-origin",
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
  });
  let json: any = null;
  try {
    json = await res.json();
  } catch {
    /* empty body */
  }
  if (!res.ok) {
    const e = json?.error ?? {};
    throw new ApiError(res.status, e.code ?? "error", e.message ?? `Request failed (${res.status})`, e.details);
  }
  return json;
}

export function errorMessage(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.code === "validation_error") {
      const first = (e.details as any)?.errors?.[0];
      return first ? `${first.loc?.slice(-1)[0] ?? "Field"}: ${first.msg}` : e.message;
    }
    return e.message;
  }
  return "Something went wrong. Please try again.";
}
