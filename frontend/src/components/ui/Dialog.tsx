import { useId } from "react";
import type { ReactNode } from "react";

import { Button } from "./Button";
import { useDismiss } from "./useDismiss";

export function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const id = useId();
  useDismiss(true, onClose, false);
  return (
    <div className="dialog-back">
      <div className="dialog" role="dialog" aria-modal="true" aria-labelledby={id}>
        <div className="dialog-head">
          <h3 id={id}>{title}</h3>
          <Button variant="ghost" icon="close" aria-label="Đóng" onClick={onClose} />
        </div>
        {children}
      </div>
    </div>
  );
}
