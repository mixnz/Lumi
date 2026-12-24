import { useState } from "react";

import { useDismiss } from "./useDismiss";

/** A "?" that shows a longer explanation when asked. */
export function Help({ text }: { text: string }) {
  const [open, setOpen] = useState(false);
  const root = useDismiss<HTMLSpanElement>(open, () => setOpen(false));
  return (
    <span className="help" ref={root}>
      <button type="button" aria-label="Giải thích" aria-expanded={open} onClick={() => setOpen(!open)}>
        ?
      </button>
      {open && <span className="popup">{text}</span>}
    </span>
  );
}
