import { useCallback, useEffect, useState } from "react";

import { usePageEvent } from "../../hooks/usePageEvent";
import { api } from "../../lib/api";

const POLL_MS = 3000;

export interface WatchStatus {
  watching: boolean;
  error: string | null;
}

/** Whether the app is reading the screen, refreshed every few seconds and whenever the page starts or stops it. */
export function useWatch(): WatchStatus {
  const [status, setStatus] = useState<WatchStatus>({ watching: false, error: null });
  const refresh = useCallback(() => api<WatchStatus>("/api/watch").then(setStatus, () => undefined), []);
  useEffect(() => {
    void refresh();
    const timer = setInterval(refresh, POLL_MS);
    return () => clearInterval(timer);
  }, [refresh]);
  usePageEvent("watch-changed", () => void refresh());
  return status;
}
