import { useState } from "react";

import { comboFromEvent } from "../../lib/keyCombo";

/**
 * A box that records the next key combination. Focus starts recording, Escape cancels,
 * Backspace clears (``onChange("")``), a combination calls ``onChange(combo)``.
 */
export function HotkeyInput({ label, value, onChange }: { label: string; value: string; onChange: (combo: string) => void }) {
  const [recording, setRecording] = useState(false);
  return (
    <label>
      {label}{" "}
      <input
        type="text"
        readOnly
        className={recording ? "hotkey-input recording" : "hotkey-input"}
        value={recording ? "Bấm tổ hợp phím…" : value || "(tắt)"}
        onFocus={() => setRecording(true)}
        onBlur={() => setRecording(false)}
        onKeyDown={(event) => {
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
    </label>
  );
}
