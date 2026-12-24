import { useServerState } from "../../lib/serverState";
import type { ServerState } from "../../lib/serverState";

export type WatchStatus = ServerState["watch"];

const IDLE: WatchStatus = { watching: false, error: null };

/** Whether the app is reading the screen. */
export function useWatch(): WatchStatus {
  return useServerState((state) => state?.watch ?? IDLE);
}
