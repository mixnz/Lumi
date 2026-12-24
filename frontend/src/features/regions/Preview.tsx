import { useEffect, useReducer, useRef, useState } from "react";

import { capture } from "./captureController";
import { CURSORS, MIN_DRAG_RATIO, dragBox, editedBox, hitTest, toRatio } from "./geometry";
import type { Box, Edit, Point } from "./geometry";
import { drawOverlay } from "./overlay";
import { useCapture } from "./useCapture";

interface Interaction {
  drag: { start: Point; now: Point } | null;
  edit: (Edit & { box: Box; moved: boolean }) | null;
}

/**
 * The still picture of the source with the regions over it. Drag on empty space to draw a region; click one to
 * select it, drag its body to move it, an edge or a corner to resize it. Every change is saved at once.
 */
export function Preview() {
  const { regions, selected, pictureUrl, hasFrame } = useCapture();
  const boxElement = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const interaction = useRef<Interaction>({ drag: null, edit: null });
  const [, redraw] = useReducer((tick: number) => tick + 1, 0);
  const [ratio, setRatio] = useState(16 / 9);

  const current = interaction.current;
  const shown = regions.map((region, index) => (current.edit?.index === index ? { ...region, ...current.edit.box } : region));

  // Drawn after every render; the canvas also follows the size of the picture.
  useEffect(() => {
    if (canvas.current) drawOverlay(canvas.current, shown, selected, current.drag ? dragBox(current.drag.start, current.drag.now) : null);
  });
  useEffect(() => {
    if (!boxElement.current) return;
    const observer = new ResizeObserver(redraw);
    observer.observe(boxElement.current);
    return () => observer.disconnect();
  }, []);

  const pointer = (event: React.PointerEvent): Point => toRatio(event.clientX, event.clientY, event.currentTarget.getBoundingClientRect());
  const size = () => ({ width: canvas.current?.clientWidth ?? 0, height: canvas.current?.clientHeight ?? 0 });

  const onDown = (event: React.PointerEvent<HTMLCanvasElement>) => {
    event.currentTarget.setPointerCapture(event.pointerId);
    const point = pointer(event);
    const hit = hitTest(point, regions, selected, size());
    if (hit) {
      capture.select(hit.index);
      const { x, y, w, h } = regions[hit.index];
      interaction.current = { drag: null, edit: { index: hit.index, mode: hit.mode, start: point, orig: { x, y, w, h }, box: { x, y, w, h }, moved: false } };
    } else {
      interaction.current = { drag: { start: point, now: point }, edit: null };
    }
    redraw();
  };

  const onMove = (event: React.PointerEvent<HTMLCanvasElement>) => {
    const point = pointer(event);
    const { edit, drag } = interaction.current;
    if (edit) {
      edit.box = editedBox(edit, point);
      edit.moved = true;
      redraw();
    } else if (drag) {
      drag.now = point;
      redraw();
    } else {
      const hit = hitTest(point, regions, selected, size());
      event.currentTarget.style.cursor = hit ? CURSORS[hit.mode] : "crosshair";
    }
  };

  const onUp = () => {
    void capture.stopLive(); // the drag is over: the picture holds still
    const { edit, drag } = interaction.current;
    interaction.current = { drag: null, edit: null };
    if (edit) {
      if (edit.moved) void capture.updateRegion(edit.index, edit.box);
      else redraw();
      return;
    }
    if (!drag) return;
    const box = dragBox(drag.start, drag.now);
    if (box.w >= MIN_DRAG_RATIO && box.h >= MIN_DRAG_RATIO) void capture.addRegion(box);
    else redraw();
  };

  const onCancel = () => {
    interaction.current = { drag: null, edit: null };
    redraw();
  };

  // As large as fits in the stage without losing the picture's shape, so the canvas is exactly over the picture.
  const fit = hasFrame ? { aspectRatio: String(ratio), width: `min(100cqw, calc(100cqh * ${ratio}))` } : undefined;

  return (
    <div className="stage">
      <div id="preview-box" ref={boxElement} className={hasFrame ? "picture live" : "picture"} style={fit}>
        <img
          id="preview"
          alt="Xem trước nguồn"
          draggable={false}
          src={pictureUrl || undefined}
          onLoad={(event) => {
            const { naturalWidth, naturalHeight } = event.currentTarget;
            if (naturalWidth && naturalHeight) setRatio(naturalWidth / naturalHeight);
            redraw();
          }}
        />
        <canvas id="overlay" ref={canvas} onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp} onPointerCancel={onCancel} />
        <p id="preview-hint" className="hint">
          Chọn nguồn để chụp ảnh, rồi kéo chuột trên ảnh để vẽ vùng chứa chữ.
        </p>
      </div>
    </div>
  );
}
