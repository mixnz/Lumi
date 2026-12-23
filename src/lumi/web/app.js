"use strict";
// Small helpers shared by the plain scripts; everything else on the page is drawn by the React parts.

const $ = (id) => document.getElementById(id);

const messageTimers = new WeakMap();

// Show a status line. A success ("ok") flashes and clears itself after a few seconds, so the next
// save is visibly a new one; an error stays until something else replaces it.
function showMessage(el, text, kind) {
  clearTimeout(messageTimers.get(el));
  el.textContent = text || "";
  el.className = "message";
  if (kind) {
    void el.offsetWidth; // restart the CSS flash
    el.className = "message " + kind;
  }
  if (text && kind === "ok") messageTimers.set(el, setTimeout(() => { el.textContent = ""; el.className = "message"; }, 3500));
}
