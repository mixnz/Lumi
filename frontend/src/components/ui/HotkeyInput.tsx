import { useState } from "react";

import { comboFromEvent } from "../../lib/keyCombo";

/**
 * A box that records the next key combination. Focus starts recording, Escape cancels,
 * Backspace clears (``onChange("")``), a combination calls ``onChange(combo)``.
 */
export function HotkeyInput({ label, value, onChange }: { label: string; value: string; onChange: (combo: string) => void }) {
  const [recording, setRecording] = useState(false);
  return (
    <input
      type="text"
      readOnly
      aria-label={label}
      className={recording ? "hotkey recording" : "hotkey"}
      value={recording ? "Bấm tổ hợp phím…" : value || "(tắt)"}
      onFocus={() => setRecording(true)}
      onBlur={() => setRecording(false)}
      onKeyDown={(event) => {
        if (event.key === "Tab") return; // the keyboard must be able to leave the box
        event.preventDefault();
        const input = event.currentTarget;
        if (event.key === "Escape") return input.blur();
        if (event.key === "Backspace" && !event.ctrlKey && !event.altKey) {
          input.blur();
          return onChange("");
        }
        const combo = comboFromEvent(event.nativeEvent);
        if (!combo) return; // only a modifier so far
        input.blur();
        onChange(combo);
      }}
    />
  );
}
