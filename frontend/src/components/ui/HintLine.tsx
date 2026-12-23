import type { ReactNode } from "react";

export function HintLine({ children }: { children: ReactNode }) {
  return <p className="hint-line">{children}</p>;
}
