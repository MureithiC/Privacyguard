export const CATEGORY_LABEL: Record<string, string> = {
  people_search: "People-search site",
  data_broker: "Data broker",
  news: "News",
  social_media: "Social media",
  forum: "Forum",
  blog: "Blog",
  directory: "Directory",
  public_record: "Public record",
  search_result: "Web page",
  other: "Other",
};

export const REQUEST_TYPE_LABEL: Record<string, string> = {
  erasure: "Erase my data",
  remove_contact_info: "Remove my contact details",
  rectification: "Correct inaccurate information",
  anonymisation: "Anonymise me",
  restriction: "Restrict processing",
  objection: "Object to processing",
  deindexing: "De-index from search",
  outdated_removal: "Remove outdated information",
  data_broker_opt_out: "Delete profile & opt out",
  access: "Get a copy of my data",
};

export const STATUS_LABEL: Record<string, string> = {
  draft: "Draft",
  awaiting_approval: "Awaiting your approval",
  ready_to_submit: "Ready to send",
  submitted: "Sent",
  delivered: "Delivered",
  acknowledged: "Acknowledged",
  verification_required: "ID check requested",
  under_review: "Under review",
  approved: "Approved",
  rejected: "Rejected",
  partially_fulfilled: "Partly done",
  removal_verified: "Removal verified",
  no_response: "No response",
  escalation_required: "Escalate",
  closed: "Closed",
};

export type Tone = "neutral" | "brand" | "ok" | "warn" | "danger" | "info";

export function requestTone(status: string): Tone {
  if (["removal_verified", "approved"].includes(status)) return "ok";
  if (["rejected", "escalation_required", "no_response"].includes(status)) return "danger";
  if (["awaiting_approval", "ready_to_submit", "verification_required", "draft"].includes(status)) return "warn";
  if (status === "closed") return "neutral";
  return "info";
}

export function findingTone(status: string): Tone {
  return (
    ({ new: "info", confirmed: "warn", rejected: "neutral", removal_requested: "info", removed: "ok", modified: "warn", reappeared: "danger" } as Record<string, Tone>)[status] ?? "neutral"
  );
}

export const FINDING_STATUS_LABEL: Record<string, string> = {
  new: "To review",
  confirmed: "Confirmed: it's me",
  rejected: "Not me",
  removal_requested: "Removal requested",
  removed: "Removed",
  modified: "Changed since last check",
  reappeared: "Reappeared",
};

export function severityTone(s: string): Tone {
  return ({ critical: "danger", high: "danger", medium: "warn", low: "info", informational: "neutral" } as Record<string, Tone>)[s] ?? "neutral";
}

export function fmtDate(iso?: string | null, withTime = false): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric", ...(withTime ? { hour: "2-digit", minute: "2-digit" } : {}) });
}

export function relative(iso?: string | null): string {
  if (!iso) return "—";
  const diff = (new Date(iso).getTime() - Date.now()) / 1000;
  const rtf = new Intl.RelativeTimeFormat(undefined, { numeric: "auto" });
  const abs = Math.abs(diff);
  if (abs < 60) return rtf.format(Math.round(diff), "second");
  if (abs < 3600) return rtf.format(Math.round(diff / 60), "minute");
  if (abs < 86400) return rtf.format(Math.round(diff / 3600), "hour");
  return rtf.format(Math.round(diff / 86400), "day");
}

export function pct(n: number): string {
  return `${Math.round(n * 100)}%`;
}

export const humanize = (s: string) => s.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
