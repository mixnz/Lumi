import type { ReactNode } from "react";

/** Controls side by side, wrapping on a narrow window. */
export function Row({ children }: { children: ReactNode }) {
  return <div className="row">{children}</div>;
}
