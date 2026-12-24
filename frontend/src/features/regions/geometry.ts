/** Rectangles are fractions of the picture (0..1), so they hold for any size it is shown at. */
export interface Box {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface Point {
  x: number;
  y: number;
}

export type EditMode = "move" | "n" | "s" | "e" | "w" | "ne" | "nw" | "se" | "sw";

export interface Edit {
  index: number;
  mode: EditMode;
  start: Point;
  orig: Box;
}

export const REGION_COLORS = ["#7cc4ff", "#ffb74d", "#81c995", "#f48fb1", "#ce93d8", "#fff176", "#80cbc4", "#ff8a65", "#a5d6a7", "#90caf9"];
export const MIN_DRAG_RATIO = 0.005;
export const EDGE_PX = 8;

export const CURSORS: Record<EditMode, string> = {
  move: "move",
  n: "ns-resize",
  s: "ns-resize",
  e: "ew-resize",
  w: "ew-resize",
  ne: "nesw-resize",
  sw: "nesw-resize",
  nw: "nwse-resize",
  se: "nwse-resize",
};

const clamp = (value: number, low: number, high: number) => Math.min(high, Math.max(low, value));

/** The point under the mouse as a fraction of the picture. */
export function toRatio(clientX: number, clientY: number, rect: { left: number; top: number; width: number; height: number }): Point {
  return { x: clamp((clientX - rect.left) / rect.width, 0, 1), y: clamp((clientY - rect.top) / rect.height, 0, 1) };
}

/** The rectangle being drawn between where the drag began and where it is now. */
export function dragBox(start: Point, now: Point): Box {
  return { x: Math.min(start.x, now.x), y: Math.min(start.y, now.y), w: Math.abs(now.x - start.x), h: Math.abs(now.y - start.y) };
}

/**
 * What is under the point: an edge or corner of the selected region (to resize it, within ``EDGE_PX`` pixels),
 * else the body of the topmost region (to move it), else nothing (to draw a new one).
 */
export function hitTest(point: Point, regions: Box[], selected: number, size: { width: number; height: number }): { index: number; mode: EditMode } | null {
  const px = point.x * size.width;
  const py = point.y * size.height;
  const current = regions[selected];
  if (current) {
    const x0 = current.x * size.width;
    const x1 = (current.x + current.w) * size.width;
    const y0 = current.y * size.height;
    const y1 = (current.y + current.h) * size.height;
    if (px >= x0 - EDGE_PX && px <= x1 + EDGE_PX && py >= y0 - EDGE_PX && py <= y1 + EDGE_PX) {
      const vertical = Math.abs(py - y0) <= EDGE_PX ? "n" : Math.abs(py - y1) <= EDGE_PX ? "s" : "";
      const horizontal = Math.abs(px - x0) <= EDGE_PX ? "w" : Math.abs(px - x1) <= EDGE_PX ? "e" : "";
      if (vertical || horizontal) return { index: selected, mode: (vertical + horizontal) as EditMode };
    }
  }
  for (let i = regions.length - 1; i >= 0; i--) {
    const r = regions[i];
    if (point.x >= r.x && point.x <= r.x + r.w && point.y >= r.y && point.y <= r.y + r.h) return { index: i, mode: "move" };
  }
  return null;
}

/** The region after dragging from ``edit.start`` to ``now``; never outside the picture or smaller than the minimum. */
export function editedBox(edit: Edit, now: Point): Box {
  const dx = now.x - edit.start.x;
  const dy = now.y - edit.start.y;
  const o = edit.orig;
  if (edit.mode === "move") return { x: clamp(o.x + dx, 0, 1 - o.w), y: clamp(o.y + dy, 0, 1 - o.h), w: o.w, h: o.h };
  let left = o.x;
  let right = o.x + o.w;
  let top = o.y;
  let bottom = o.y + o.h;
  if (edit.mode.includes("w")) left = clamp(left + dx, 0, right - MIN_DRAG_RATIO);
  if (edit.mode.includes("e")) right = clamp(right + dx, left + MIN_DRAG_RATIO, 1);
  if (edit.mode.includes("n")) top = clamp(top + dy, 0, bottom - MIN_DRAG_RATIO);
  if (edit.mode.includes("s")) bottom = clamp(bottom + dy, top + MIN_DRAG_RATIO, 1);
  return { x: left, y: top, w: right - left, h: bottom - top };
}

/** The next free "Vùng N" name (case-insensitive). */
export function nextRegionName(names: string[]): string {
  const used = new Set(names.map((name) => name.toLowerCase()));
  let n = names.length + 1;
  while (used.has(`vùng ${n}`)) n += 1;
  return `Vùng ${n}`;
}
