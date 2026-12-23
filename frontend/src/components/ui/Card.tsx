import type { ReactNode } from "react";

import { HintLine } from "./HintLine";

/** A titled block of the settings page, with an optional explanation under the title. */
export function Card({ id, title, hint, children }: { id?: string; title: string; hint?: string; children: ReactNode }) {
  return (
    <section id={id} className="card">
      <h3>{title}</h3>
      {hint && <HintLine>{hint}</HintLine>}
      {children}
    </section>
  );
}
