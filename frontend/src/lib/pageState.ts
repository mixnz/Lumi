/**
 * What this window itself decides and several parts need: which view and tab are open, whether the Start button's
 * capture is running, that the active profile was loaded again, and a note about the profile.
 */
import { createStore } from "./store";

export type View = "profile" | "settings";
export type Sub = "regions" | "glossary" | "custom";
export type SettingsTab = "translate" | "voice" | "general" | "extra";

export interface CaptureView {
  running: boolean;
  frame: { width: number; height: number } | null;
}

export interface PageState {
  view: View;
  sub: Sub;
  settingsTab: SettingsTab;
  /** The glossary tab holds text that is not saved yet. */
  glossaryDirty: boolean;
  capture: CaptureView | null;
  /** What the active profile reads. */
  input: "screen" | "audio";
  /** Grows each time the active profile was (re)loaded: parts that show it read it again. */
  profileVersion: number;
  /** ``version`` grows with each note, so the same text twice is shown twice; 0 = none yet. */
  note: { text: string; version: number };
}

const INITIAL: PageState = { view: "profile", sub: "regions", settingsTab: "translate", glossaryDirty: false, capture: null, input: "screen", profileVersion: 0, note: { text: "", version: 0 } };
const store = createStore<PageState>(INITIAL);

export const pageState = store.get;
export const subscribePageState = store.subscribe;

export function setPageState<K extends keyof PageState>(key: K, value: PageState[K]): void {
  store.set({ ...store.get(), [key]: value });
}

export function profileLoaded(): void {
  setPageState("profileVersion", pageState().profileVersion + 1);
}

export function sendNote(text: string): void {
  setPageState("note", { text, version: pageState().note.version + 1 });
}

/** For tests. */
export function resetPageState(): void {
  store.set(INITIAL);
}
