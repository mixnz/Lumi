const KEY_NAMES: Record<string, string> = {
  BracketLeft: "[", BracketRight: "]", Semicolon: ";", Equal: "=", Comma: ",", Minus: "-", Period: ".",
  Slash: "/", Backquote: "`", Backslash: "\\", Quote: "'", Space: "Space", Tab: "Tab", Enter: "Enter",
  Insert: "Insert", Delete: "Delete", Home: "Home", End: "End", PageUp: "PageUp", PageDown: "PageDown",
  ArrowLeft: "Left", ArrowUp: "Up", ArrowRight: "Right", ArrowDown: "Down",
};

type KeyEventLike = Pick<KeyboardEvent, "code" | "ctrlKey" | "altKey" | "shiftKey" | "metaKey">;

/** "Ctrl+Alt+[" from a key press, or "" when only a modifier is held (or the key cannot be a hotkey). */
export function comboFromEvent(event: KeyEventLike): string {
  const code = event.code;
  let key = KEY_NAMES[code];
  if (!key && /^Key[A-Z]$/.test(code)) key = code.slice(3);
  if (!key && /^Digit[0-9]$/.test(code)) key = code.slice(5);
  if (!key && /^F([1-9]|1[0-9]|2[0-4])$/.test(code)) key = code;
  if (!key) return "";
  const parts: string[] = [];
  if (event.ctrlKey) parts.push("Ctrl");
  if (event.altKey) parts.push("Alt");
  if (event.shiftKey) parts.push("Shift");
  if (event.metaKey) parts.push("Win");
  return [...parts, key].join("+");
}
