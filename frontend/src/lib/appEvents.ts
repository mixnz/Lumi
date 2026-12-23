/**
 * Talks with the parts of the page that are not React yet, through window events named ``lumi:<name>``.
 * ``announce`` sends one; plain scripts listen with ``window.addEventListener``.
 */
export type AppEvent =
  | "components-changed"
  | "engines-changed"
  | "profile-saved" // the profile form saved: reload the profile elsewhere
  | "profile-copy" // asks the page to copy the current profile (it asks for the name)
  | "profile-delete"; // asks the page to delete the current profile (it confirms)

export function announce(name: AppEvent, detail?: unknown): void {
  window.dispatchEvent(new CustomEvent("lumi:" + name, { detail }));
}

/** Events sent by the plain page. */
export type PageEvent =
  | "profile-changed" // the active profile was (re)loaded
  | "sub-changed"; // the profile view changed its tab; detail is "regions" | "glossary" | "advanced"
