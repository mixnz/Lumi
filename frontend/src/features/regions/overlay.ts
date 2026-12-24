import { REGION_COLORS } from "./geometry";
import type { Box } from "./geometry";

const HANDLES: [number, number][] = [[0, 0], [0.5, 0], [1, 0], [0, 0.5], [1, 0.5], [0, 1], [0.5, 1], [1, 1]];

/** The text, cut with "…" until it is no wider than ``width``, so that neighbouring labels stay readable. */
export function fitLabel(ctx: Pick<CanvasRenderingContext2D, "measureText">, text: string, width: number): string {
  if (ctx.measureText(text).width <= width) return text;
  let cut = text.length;
  while (cut > 0 && ctx.measureText(text.slice(0, cut) + "…").width > width) cut -= 1;
  return text.slice(0, cut) + "…";
}

/** Draws every region over the picture, handles on the selected one, and the rectangle being dragged. */
export function drawOverlay(
  canvas: HTMLCanvasElement,
  regions: (Box & { name: string })[],
  selected: number,
  dragging: Box | null,
): void {
  const ratio = window.devicePixelRatio || 1;
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  if (!width || !height) return;
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  ctx.scale(ratio, ratio);
  ctx.clearRect(0, 0, width, height);
  ctx.font = "13px system-ui, sans-serif";
  regions.forEach((r, i) => {
    const color = REGION_COLORS[i % REGION_COLORS.length];
    ctx.lineWidth = i === selected ? 3 : 2;
    ctx.strokeStyle = color;
    ctx.fillStyle = color + "22";
    ctx.fillRect(r.x * width, r.y * height, r.w * width, r.h * height);
    ctx.strokeRect(r.x * width, r.y * height, r.w * width, r.h * height);
    const label = fitLabel(ctx, `${i + 1} · ${r.name}`, Math.max(r.w * width - 10, 90));
    const top = Math.max(0, r.y * height - 18);
    ctx.fillStyle = color;
    ctx.fillRect(r.x * width, top, ctx.measureText(label).width + 10, 18);
    ctx.fillStyle = "#0b0d10";
    ctx.fillText(label, r.x * width + 5, top + 13);
    ctx.fillStyle = color;
    if (i === selected) {
      for (const [hx, hy] of HANDLES) ctx.fillRect((r.x + r.w * hx) * width - 4, (r.y + r.h * hy) * height - 4, 8, 8);
    }
  });
  if (dragging) {
    ctx.setLineDash([6, 4]);
    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = 1.5;
    ctx.strokeRect(dragging.x * width, dragging.y * height, dragging.w * width, dragging.h * height);
    ctx.setLineDash([]);
  }
}
