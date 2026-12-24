import { useEffect, useState } from "react";

import { api } from "../../lib/api";
import { useServerState } from "../../lib/serverState";
import type { EnginesView } from "../../lib/types";

export interface Translators {
  /** How many rows are switched on. */
  count: number;
  /** The name of the first of them. */
  name: string;
}

/** The rows that translate; null until known. Follows the translators list. */
export function useTranslators(): Translators | null {
  const [translators, setTranslators] = useState<Translators | null>(null);
  const revision = useServerState((state) => state?.revision);
  useEffect(() => {
    api<EnginesView>("/api/engines").then((view) => {
      const on = view.entries.filter((entry) => entry.enabled);
      setTranslators({ count: on.length, name: on[0]?.label ?? "" });
    }, () => undefined);
  }, [revision]);
  return translators;
}
