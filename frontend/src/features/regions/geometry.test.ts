import { MIN_DRAG_RATIO, dragBox, editedBox, hitTest, nextRegionName, toRatio } from "./geometry";

const size = { width: 1000, height: 500 };
const region = { x: 0.2, y: 0.2, w: 0.4, h: 0.4 };

describe("toRatio", () => {
  it("turns the mouse position into a fraction and keeps it inside the picture", () => {
    const rect = { left: 100, top: 50, width: 200, height: 100 };
    expect(toRatio(200, 100, rect)).toEqual({ x: 0.5, y: 0.5 });
    expect(toRatio(0, 1000, rect)).toEqual({ x: 0, y: 1 });
  });
});

describe("dragBox", () => {
  it("is the same rectangle whichever way it is dragged", () => {
    expect(dragBox({ x: 0.5, y: 0.5 }, { x: 0.2, y: 0.9 })).toEqual({ x: 0.2, y: 0.5, w: 0.3, h: 0.4 });
  });
});

describe("hitTest", () => {
  it("finds the body of a region to move it", () => {
    expect(hitTest({ x: 0.4, y: 0.4 }, [region], -1, size)).toEqual({ index: 0, mode: "move" });
  });

  it("prefers the topmost region where they overlap", () => {
    expect(hitTest({ x: 0.4, y: 0.4 }, [region, region], -1, size)?.index).toBe(1);
  });

  it("finds edges and corners of the selected region only", () => {
    expect(hitTest({ x: 0.2, y: 0.4 }, [region], 0, size)).toEqual({ index: 0, mode: "w" });
    expect(hitTest({ x: 0.6, y: 0.6 }, [region], 0, size)).toEqual({ index: 0, mode: "se" });
    expect(hitTest({ x: 0.2, y: 0.2 }, [region], 0, size)).toEqual({ index: 0, mode: "nw" });
    expect(hitTest({ x: 0.2, y: 0.4 }, [region], -1, size)).toEqual({ index: 0, mode: "move" });
  });

  it("finds nothing on empty space", () => {
    expect(hitTest({ x: 0.9, y: 0.9 }, [region], 0, size)).toBeNull();
  });
});

describe("editedBox", () => {
  const start = { x: 0.3, y: 0.3 };
  it("moves without leaving the picture", () => {
    const edit = { index: 0, mode: "move" as const, start, orig: region };
    expect(editedBox(edit, { x: 0.4, y: 0.35 })).toEqual({ x: expect.closeTo(0.3), y: expect.closeTo(0.25), w: 0.4, h: 0.4 });
    expect(editedBox(edit, { x: 5, y: 5 })).toEqual({ x: 0.6, y: 0.6, w: 0.4, h: 0.4 });
  });

  it("resizes from an edge and keeps the opposite edge still", () => {
    const edit = { index: 0, mode: "e" as const, start, orig: region };
    const box = editedBox(edit, { x: 0.5, y: 0.3 });
    expect(box.x).toBe(0.2);
    expect(box.x + box.w).toBeCloseTo(0.8);
  });

  it("never collapses below the minimum or flips over", () => {
    const edit = { index: 0, mode: "w" as const, start, orig: region };
    const box = editedBox(edit, { x: 5, y: 0.3 });
    expect(box.w).toBeCloseTo(MIN_DRAG_RATIO);
    expect(box.x + box.w).toBeCloseTo(0.6);
  });
});

describe("nextRegionName", () => {
  it("skips names already used", () => {
    expect(nextRegionName([])).toBe("Vùng 1");
    expect(nextRegionName(["Vùng 2"])).toBe("Vùng 3");
    expect(nextRegionName(["vùng 2", "Khác"])).toBe("Vùng 3");
  });
});
