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

export interface ComponentItem {
  id: string;
  title: string;
  description: string;
  size_mb: number;
  state: "missing" | "installing" | "ready" | "failed";
  progress: number;
  error: string | null;
}

export interface TranslatorInfo {
  name: string;
  local: boolean;
  configured: boolean;
  default_model?: string;
  default_base_url?: string;
}

export interface EngineEntry {
  id: string;
  kind: "cloud" | "local";
  label: string;
  provider: string;
  model: string;
  base_url: string;
  has_key: boolean;
  key_hint: string;
  enabled: boolean;
  cache: boolean;
  state?: "stopped" | "starting" | "running" | "failed";
  error?: string | null;
}

export interface EnginesView {
  translators: TranslatorInfo[];
  entries: EngineEntry[];
}

export interface Profile {
  id: string;
  name: string;
  never_translate: string[];
  glossary: Record<string, string>;
  translator_provider: string;
  translator_model: string;
  source_language: string;
  context_lines: number;
  poll_ms: number;
  stable_ms: number;
  fast_poll_ms: number;
  input?: "screen" | "audio";
  skip_backlog?: boolean;
  captions_only?: boolean;
  recognizer?: "parakeet" | "whisper-base" | "whisper-small" | "whisper-remote";
  [other: string]: unknown; // source, regions: owned by other parts of the page
}

export interface Language {
  code: string;
  title: string;
}
