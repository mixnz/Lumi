import { useCallback, useEffect, useState } from "react";

import { usePageEvent } from "../../hooks/usePageEvent";
import { api } from "../../lib/api";

export interface ProfileItem {
  id: string;
  name: string;
}

/** The profiles and which one is active; read again whenever the page loads or changes a profile. */
export function useProfileList(): { profiles: ProfileItem[]; active: string } {
  const [state, setState] = useState<{ profiles: ProfileItem[]; active: string }>({ profiles: [], active: "" });
  const load = useCallback(() => api<{ profiles: ProfileItem[]; active: string }>("/api/profiles").then(setState, () => undefined), []);
  useEffect(() => {
    void load();
  }, [load]);
  usePageEvent("profile-changed", () => void load());
  return state;
}
