/**
 * What the plain page knows and the React parts need at mount time: it keeps the latest value here and sends
 * a ``lumi:<name>`` event on every change (see ``usePageEvent``), so a part that mounts late is not left blind.
 */
export type View = "profile" | "settings";

export interface CaptureView {
  running: boolean;
  frame: { width: number; height: number } | null;
}

export interface PageState {
  view: View;
  capture: CaptureView | null;
}

declare global {
  interface Window {
    lumiPage?: Partial<PageState>;
  }
}

export function pageState(): PageState {
  return { view: "profile", capture: null, ...window.lumiPage };
}
