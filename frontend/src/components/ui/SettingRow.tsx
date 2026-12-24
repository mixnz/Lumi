import type { ReactNode } from "react";

import { Help } from "./Help";

/** One setting: its name (and short description) on the left, its controls on the right. */
export function SettingRow({ label, description, help, children }: { label: ReactNode; description?: ReactNode; help?: string; children?: ReactNode }) {
  return (
    <div className="setting-row">
      <div className="setting-text">
        <div>
          {label}
          {help && <Help text={help} />}
        </div>
        {description && <div className="muted small">{description}</div>}
      </div>
      {children}
    </div>
  );
}
