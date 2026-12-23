import { useEffect, useState } from "react";

import { api } from "../../lib/api";
import type { EnginesView } from "../../lib/types";

const POLL_MS = 2000;

/** How many translator rows are switched on; null until known. Follows the translators list. */
export function useTranslatorCount(): number | null {
  const [count, setCount] = useState<number | null>(null);
  useEffect(() => {
    const refresh = () => api<EnginesView>("/api/engines").then((view) => setCount(view.entries.filter((e) => e.enabled).length), () => undefined);
    void refresh();
    const timer = setInterval(refresh, POLL_MS);
    window.addEventListener("lumi:engines-changed", refresh);
    return () => {
      clearInterval(timer);
      window.removeEventListener("lumi:engines-changed", refresh);
    };
  }, []);
  return count;
}
