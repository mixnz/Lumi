/**
 * Talks with the parts of the page that are not React yet, through window events named ``lumi:<name>``.
 * ``announce`` sends one; plain scripts listen with ``window.addEventListener``.
 */
export type AppEvent =
  | "components-changed"
  | "engines-changed"
  | "profile-saved" // the profile form saved: reload the profile elsewhere
  | "profile-copy" // asks the page to copy the current profile (it asks for the name)
  | "profile-delete" // asks the page to delete the current profile (it confirms)
  | "profile-add" // asks the page to create a profile (it asks for the name)
  | "open-settings" // show the general settings
  | "open-profile" // show a profile; detail: { id?: string; regions?: boolean } (switch to it / open the regions tab)
  | "open-sub" // open a tab of the profile view; detail: "regions" | "glossary" | "advanced"
  | "run-toggle"; // the Start / Stop button

export function announce(name: AppEvent, detail?: unknown): void {
  window.dispatchEvent(new CustomEvent("lumi:" + name, { detail }));
}

/** Events sent by the plain page. */
export type PageEvent =
  | "profile-changed" // the active profile was (re)loaded
  | "sub-changed" // the profile view changed its tab; detail is "regions" | "glossary" | "advanced"
  | "profile-message" // a note for the profile head; detail: { text, kind? }
  | "view-changed" // "profile" | "settings" is showing; see ``pageState``
  | "watch-changed" // reading started or stopped, refresh the watch status
  | "capture-changed"; // the source capture of the Start button changed; see ``pageState``
