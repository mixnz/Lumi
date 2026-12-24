import type { ServerState } from "./serverState";

/** A server state for tests: nothing happening, with the given parts replaced. */
export function stateWith(over: Partial<ServerState> = {}): ServerState {
  return {
    watch: { watching: false, error: null },
    capture: { running: false, source_id: null, frame: null },
    local_models: [],
    components: [],
    revision: "boot-0",
    ...over,
  };
}
