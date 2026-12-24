import { useEffect, useState } from "react";

import { api } from "../../lib/api";
import { useServerState } from "../../lib/serverState";
import type { EnginesView } from "../../lib/types";

/** How many translator rows are switched on; null until known. Follows the translators list. */
export function useTranslatorCount(): number | null {
  const [count, setCount] = useState<number | null>(null);
  const revision = useServerState((state) => state?.revision);
  useEffect(() => {
    api<EnginesView>("/api/engines").then((view) => setCount(view.entries.filter((e) => e.enabled).length), () => undefined);
  }, [revision]);
  return count;
}
