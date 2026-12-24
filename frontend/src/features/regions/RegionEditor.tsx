import { useEffect } from "react";

import { Button } from "../../components/ui";
import { usePageState } from "../../hooks/usePageState";
import { capture } from "./captureController";
import { Preview } from "./Preview";
import { RegionCard } from "./RegionCard";
import { SourcePicker } from "./SourcePicker";
import { useCapture } from "./useCapture";

const TYPING = ["INPUT", "TEXTAREA", "SELECT"];

/** The "Vùng đọc" tab: the picture with its regions, the source picker and one card per region. */
export function RegionEditor() {
  const { regions, selected, live, snapshotBusy, message, engines, ocr } = useCapture();
  const view = usePageState("view", "view-changed");
  const sub = usePageState("sub", "sub-changed");
  const visible = view === "profile" && sub === "regions";

  useEffect(() => capture.setVisible(visible), [visible]);

  useEffect(() => {
    if (!visible) return;
    const onKey = (event: KeyboardEvent) => {
      const typing = TYPING.includes(document.activeElement?.tagName ?? "");
      if (event.key === "Delete" && !typing && capture.getState().selected >= 0) void capture.removeRegion(capture.getState().selected);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [visible]);

  return (
    <section id="sub-regions" className="regions-layout" hidden={sub !== "regions"}>
      <Preview />
      <aside className="regions-side">
        <Button
          id="capture-snapshot"
          className="wide"
          title="Cập nhật ảnh liên tục để kéo vùng; ảnh đứng yên lại khi kéo xong hoặc bấm Hủy"
          disabled={snapshotBusy}
          onClick={() => void capture.toggleLive()}
        >
          {live ? "Hủy" : "Chụp thêm ảnh"}
        </Button>
        <SourcePicker />
        {regions.length > 0 && (
          <div id="regions" className="region-list">
            {regions.map((region, index) => (
              <RegionCard key={index} region={region} index={index} selected={index === selected} engines={engines} result={ocr[region.name]} />
            ))}
          </div>
        )}
        <p id="regions-message" className="message" role="status">
          {message}
        </p>
      </aside>
    </section>
  );
}
