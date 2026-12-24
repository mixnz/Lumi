/**
 * What the page controller knows and several parts need: which view and tab are open, and whether the Start
 * button's capture is running. The controller changes it with ``setPageState``, which also sends the matching
 * ``lumi:<event>`` so parts re-read it (``usePageState``); a part that mounts late reads the current value.
 */
export type View = "profile" | "settings";
export type Sub = "regions" | "glossary" | "advanced";

export interface CaptureView {
  running: boolean;
  frame: { width: number; height: number } | null;
}

export interface PageState {
  view: View;
  sub: Sub;
  capture: CaptureView | null;
}

const INITIAL: PageState = { view: "profile", sub: "regions", capture: null };
let state: PageState = INITIAL;

export function pageState(): PageState {
  return state;
}

const EVENTS: { [K in keyof PageState]: string } = { view: "view-changed", sub: "sub-changed", capture: "capture-changed" };

/** Changes one value and tells the parts that watch it (``sub-changed`` carries the new tab as its detail). */
export function setPageState<K extends keyof PageState>(key: K, value: PageState[K]): void {
  state = { ...state, [key]: value };
  window.dispatchEvent(new CustomEvent("lumi:" + EVENTS[key], { detail: value }));
}

/** For tests. */
export function resetPageState(): void {
  state = INITIAL;
}
