"use client";

import { useMeta } from "@/lib/hooks";

/** Credits for the free data sources in use. Some sources ask for this as a condition of free use. */
export function Credits({ className }: { className?: string }) {
  const meta = useMeta();
  const list: any[] = meta?.attributions ?? [];
  if (!list.length) return null;
  return (
    <p className={className ?? "text-xs text-muted"}>
      Data sources:{" "}
      {list.map((a, i) => (
        <span key={a.name}>
          {i > 0 && " · "}
          <a href={a.url} target="_blank" rel="noopener noreferrer" className="underline">{a.name}</a> ({a.for})
        </span>
      ))}
    </p>
  );
}
