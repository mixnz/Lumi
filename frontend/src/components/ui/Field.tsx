import type { ReactNode } from "react";

/** A label above its control, in the page's own "field" style. */
export function Field({ label, children }: { label: ReactNode; children: ReactNode }) {
  return (
    <label className="field">
      {label}
      {children}
    </label>
  );
}
