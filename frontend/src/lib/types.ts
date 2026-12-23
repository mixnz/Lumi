// Shapes of what the Python API returns (see docs/architecture/api.md).

export type EngineState = "none" | "loading" | "ready" | "failed";

export interface EngineStatus {
  state: EngineState;
  profile: string | null;
  error: string | null;
}

export interface StatusResponse {
  engine: EngineStatus;
  profiles: string[];
}

export interface SpeechServerView {
  paired: boolean;
  name: string | null;
  url: string | null;
  active: boolean;
}

export interface ServerStatus {
  reachable: boolean;
  name?: string | null;
  profile?: string | null;
  state?: "loading" | "ready" | "failed" | null;
  error?: string | null;
}

export interface FoundServer {
  name: string;
  address: string;
  profile: string;
}

export interface DuckingConfig {
  enabled: boolean;
  level: number;
}
