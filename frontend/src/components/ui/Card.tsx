import type { ReactNode } from "react";

import { Help } from "./Help";

/** A block of settings rows, with an optional title, explanation and action beside it. */
export function Card({ id, title, help, action, children }: { id?: string; title?: string; help?: string; action?: ReactNode; children: ReactNode }) {
  return (
    <section id={id} className="card">
      {title && (
        <div className="card-head">
          <h3>{title}</h3>
          {help && <Help text={help} />}
          <span className="sp" />
          {action}
        </div>
      )}
      {children}
    </section>
  );
}
