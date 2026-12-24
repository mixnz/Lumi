import { useState } from "react";
import type { ReactNode } from "react";

import { Button } from "./Button";
import type { Variant } from "./Button";
import { Icon } from "./Icon";
import { useDismiss } from "./useDismiss";

/** A button that opens a panel under itself; choosing something in the panel closes it. */
export function Menu({
  label,
  children,
  variant,
  chevron = true,
  align = "left",
}: {
  label: ReactNode;
  children: ReactNode;
  variant?: Variant;
  chevron?: boolean;
  align?: "left" | "right";
}) {
  const [open, setOpen] = useState(false);
  const root = useDismiss<HTMLDivElement>(open, () => setOpen(false));
  return (
    <div className="menu" ref={root}>
      <Button variant={variant} aria-expanded={open} onClick={() => setOpen(!open)}>
        {label}
        {chevron && <Icon name="chevron" />}
      </Button>
      {open && (
        <div className={`popup ${align}`} onClick={(event) => (event.target as Element).closest("button") && setOpen(false)}>
          {children}
        </div>
      )}
    </div>
  );
}
