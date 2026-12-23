import { comboFromEvent } from "./keyCombo";

const press = (code: string, mods: Partial<Record<"ctrlKey" | "altKey" | "shiftKey" | "metaKey", boolean>> = {}) =>
  comboFromEvent({ code, ctrlKey: false, altKey: false, shiftKey: false, metaKey: false, ...mods });

describe("comboFromEvent", () => {
  it("names a key with its modifiers in a fixed order", () => {
    expect(press("BracketLeft", { altKey: true, ctrlKey: true })).toBe("Ctrl+Alt+[");
    expect(press("KeyA", { shiftKey: true, metaKey: true })).toBe("Shift+Win+A");
    expect(press("F12")).toBe("F12");
    expect(press("Digit5")).toBe("5");
  });

  it("returns nothing while only a modifier is held", () => {
    expect(press("ControlLeft", { ctrlKey: true })).toBe("");
  });
});
