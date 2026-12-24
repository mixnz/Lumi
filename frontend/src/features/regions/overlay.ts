import { REGION_COLORS } from "./geometry";
import type { Box } from "./geometry";

const HANDLES: [number, number][] = [[0, 0], [0.5, 0], [1, 0], [0, 0.5], [1, 0.5], [0, 1], [0.5, 1], [1, 1]];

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
    ctx.fillStyle = color;
    ctx.fillText(r.name, r.x * width + 4, Math.max(14, r.y * height - 5));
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
