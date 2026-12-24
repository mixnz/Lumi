import { useEffect } from "react";

import { Button } from "../../components/ui";
import { MAX_REGIONS, capture } from "./captureController";
import { useCapture } from "./useCapture";

const VISIBLE_MS = 6000;

export function UndoToast() {
  const { removed, regions } = useCapture();
  useEffect(() => {
    if (!removed) return;
    const timer = setTimeout(() => capture.dismissUndo(), VISIBLE_MS);
    return () => clearTimeout(timer);
  }, [removed]);

  if (!removed || regions.length >= MAX_REGIONS) return null;
  return (
    <div className="toast">
      <span>Đã xóa “{removed.region.name}”</span>
      <Button onClick={() => void capture.undoRemove()}>Hoàn tác</Button>
    </div>
  );
}
