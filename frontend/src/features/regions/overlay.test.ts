import { fitLabel } from "./overlay";

const ctx = { measureText: (text: string) => ({ width: text.length * 10 }) as TextMetrics };

describe("fitLabel", () => {
  it("keeps a label that fits and shortens one that does not", () => {
    expect(fitLabel(ctx, "1 · Short", 200)).toBe("1 · Short");
    expect(fitLabel(ctx, "1 · A very long region name", 100)).toBe("1 · A ver…");
    expect(fitLabel(ctx, "1 · Name", 0)).toBe("…");
  });
});
