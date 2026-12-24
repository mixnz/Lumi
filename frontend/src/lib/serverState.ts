/** What the server says is going on. It sends this over ``/ws`` when something changes, so nothing here polls. */
import { useSyncExternalStore } from "react";

import { eventStream } from "./events";
import type { EventStream } from "./events";
import { createStore } from "./store";
import type { EngineEntry } from "./types";

export interface ServerState {
  watch: { watching: boolean; error: string | null };
  capture: { running: boolean; source_id: string | null; frame: { width: number; height: number } | null };
  local_models: { id: string; state: EngineEntry["state"]; error: string | null }[];
  components: { id: string; state: string }[];
  /** Changes after every request that changed something (in this window or another) and on a server restart. */
  revision: string;
}

const store = createStore<ServerState | null>(null);
let source: EventStream | null = null;

export const serverState = store.get;

/** Takes a state from the server (public for tests). */
export const receiveServerState = store.set;

export function subscribeServerState(listener: () => void): () => void {
  const stream = eventStream();
  if (stream !== source) {
    source = stream;
    stream.on("state", receiveServerState);
  }
  return store.subscribe(listener);
}

/** One part of the state; ``select`` must return a value that stays the same while the state does. */
export function useServerState<T>(select: (state: ServerState | null) => T): T {
  return useSyncExternalStore(subscribeServerState, () => select(store.get()));
}

/** For tests. */
export function resetServerState(): void {
  store.set(null);
}
