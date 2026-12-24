import type { ReactNode } from "react";

export type Kind = "ok" | "bad" | "";

/** A small status pill. */
export function Badge({ kind = "", title, children }: { kind?: Kind; title?: string; children: ReactNode }) {
  return (
    <span className={kind ? `badge ${kind}` : "badge"} title={title}>
      {children}
    </span>
  );
}
