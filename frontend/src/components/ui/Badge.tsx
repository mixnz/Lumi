import type { ReactNode } from "react";

export type Kind = "ok" | "bad" | "";

/** A small status pill. With ``onClick`` it is a button-like badge. */
export function Badge({ kind = "", title, onClick, children }: { kind?: Kind; title?: string; onClick?: () => void; children: ReactNode }) {
  return (
    <span className={kind ? `badge ${kind}` : "badge"} title={title} onClick={onClick} style={onClick ? { cursor: "pointer" } : undefined}>
      {children}
    </span>
  );
}
