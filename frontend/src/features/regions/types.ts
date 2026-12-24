import type { Box } from "./geometry";

/** What a profile reads: the screen, or the sound of one window. */
export type InputKind = "screen" | "audio";
export type Recognizer = "parakeet" | "whisper-base" | "whisper-small" | "whisper-remote";

export interface Source {
  id: string;
  kind: "monitor" | "window";
  title: string;
  width: number;
  height: number;
  minimized?: boolean;
}

export interface Region extends Box {
  name: string;
  action: "speak" | "subtitle";
  engine: "rapidocr" | "windows";
  mode?: "auto" | "manual";
  [other: string]: unknown;
}

export interface EngineAvailability {
  windows: boolean;
  rapidocr: boolean;
}

export interface CaptureStatus {
  running: boolean;
  frame: { width: number; height: number } | null;
}

export interface OcrResult {
  text: string;
  bad: boolean;
}

/** Windows get a new handle each run, so a profile remembers a window by its title. */
export function sourceKey(source: Source): string {
  return source.kind === "monitor" ? source.id : "window:" + source.title;
}

/** The listed source a profile's saved key points at (a window may match by part of its title). */
export function findSavedSource(sources: Source[], saved: string): Source | undefined {
  if (!saved) return undefined;
  return (
    sources.find((source) => sourceKey(source) === saved) ??
    sources.find((source) => source.kind === "window" && saved.startsWith("window:") && (source.title.includes(saved.slice(7)) || saved.slice(7).includes(source.title)))
  );
}

export function sourceLabel(source: Source): string {
  return (source.kind === "monitor" ? "Màn hình: " : "Cửa sổ: ") + source.title + ` (${source.width}×${source.height})` + (source.minimized ? " — đang thu nhỏ" : "");
}
