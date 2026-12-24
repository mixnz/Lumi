import { useCallback, useEffect, useState } from "react";

import { usePageState } from "../../hooks/usePageState";
import { api } from "../../lib/api";

export interface ProfileItem {
  id: string;
  name: string;
}

/** The profiles and which one is active; read again whenever the page loads or changes a profile. */
export function useProfileList(): { profiles: ProfileItem[]; active: string } {
  const [state, setState] = useState<{ profiles: ProfileItem[]; active: string }>({ profiles: [], active: "" });
  const load = useCallback(() => api<{ profiles: ProfileItem[]; active: string }>("/api/profiles").then(setState, () => undefined), []);
  const version = usePageState("profileVersion");
  useEffect(() => {
    void load();
  }, [load, version]);
  return state;
}
