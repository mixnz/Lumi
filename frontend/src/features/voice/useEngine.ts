import { useCallback, useEffect, useState } from "react";

import { useStreamEvent } from "../../hooks/useStreamEvent";
import { api } from "../../lib/api";
import type { EngineStatus, StatusResponse } from "../../lib/types";

const NONE: EngineStatus = { state: "none", profile: null, error: null };

/** The speech engines on offer and the state of the loaded one, kept live from the server's events. */
export function useEngine(): { profiles: string[]; status: EngineStatus } {
  const [profiles, setProfiles] = useState<string[]>([]);
  const [status, setStatus] = useState<EngineStatus>(NONE);

  const refresh = useCallback(async () => {
    const data = await api<StatusResponse>("/api/status");
    setProfiles(data.profiles);
    setStatus(data.engine);
  }, []);

  useEffect(() => {
    refresh().catch(() => undefined);
  }, [refresh]);
  useStreamEvent<EngineStatus>("engine", setStatus, () => void refresh());
  return { profiles, status };
}
