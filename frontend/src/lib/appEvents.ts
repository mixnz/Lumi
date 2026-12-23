/**
 * Tells the parts of the page that are not React yet that something changed.
 * They listen with ``window.addEventListener("lumi:<name>", ...)``.
 */
export type AppEvent = "components-changed" | "engines-changed";

export function announce(name: AppEvent): void {
  window.dispatchEvent(new CustomEvent("lumi:" + name));
}
