import { useEffect } from "react";

import { Button, Select } from "../../components/ui";
import { usePageState } from "../../hooks/usePageState";
import { useWatch } from "../shell/useWatch";
import { AudioPanel } from "./AudioPanel";
import { capture } from "./captureController";
import type { InputKind } from "./types";
import { Preview } from "./Preview";
import { RegionForm } from "./RegionForm";
import { RegionNumbers } from "./RegionNumbers";
import { SourcePicker } from "./SourcePicker";
import { UndoToast } from "./UndoToast";
import { useCapture } from "./useCapture";

const TYPING = ["INPUT", "TEXTAREA", "SELECT"];

/** The "Vùng đọc" tab: the picture with its regions on the left, the selected region's form on the right. */
export function RegionEditor() {
  const { regions, selected, live, snapshotBusy, message, engines, ocr, input, capturing } = useCapture();
  const { watching } = useWatch();
  const view = usePageState("view");
  const sub = usePageState("sub");
  const visible = view === "profile" && sub === "regions";
  const audio = input === "audio";
  const region = regions[selected];

  useEffect(() => capture.setVisible(visible), [visible]);

  useEffect(() => {
    if (!visible || audio) return;
    const onKey = (event: KeyboardEvent) => {
      const typing = TYPING.includes(document.activeElement?.tagName ?? "");
      if (event.key === "Delete" && !typing && capture.getState().selected >= 0) void capture.removeRegion(capture.getState().selected);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [visible, audio]);

  const inputPicker = (
    <Select
      aria-label="Đọc từ"
      options={[
        { value: "screen", label: "Đọc từ màn hình" },
        { value: "audio", label: "Đọc từ âm thanh" },
      ]}
      value={input}
      disabled={capturing || watching}
      onChange={(event) => void capture.chooseInput(event.target.value as InputKind)}
    />
  );

  if (audio) {
    return (
      <section id="sub-regions" hidden={sub !== "regions"}>
        <div className="toolbar audio-toolbar">
          {inputPicker}
          <SourcePicker />
        </div>
        <p id="regions-message" className="message" role="status">
          {message}
        </p>
        <AudioPanel />
      </section>
    );
  }

  return (
    <section id="sub-regions" className="regions-layout" hidden={sub !== "regions"}>
      <div className="regions-main">
        <div className="toolbar">
          {inputPicker}
          <SourcePicker />
          <Button
            id="capture-snapshot"
            title="Cập nhật ảnh liên tục để kéo vùng; ảnh đứng yên lại khi kéo xong"
            disabled={snapshotBusy}
            onClick={() => void capture.toggleLive()}
          >
            {live ? "Dừng" : "Làm mới ảnh"}
          </Button>
          <span className="sp" />
          <span className="muted small">Kéo trên ảnh để thêm vùng</span>
        </div>
        <p id="regions-message" className="message" role="status">
          {message}
        </p>
        <Preview />
      </div>
      <aside className="panel">
        <RegionNumbers regions={regions} selected={selected} />
        {region ? (
          <RegionForm key={selected} region={region} index={selected} engines={engines} result={ocr[region.name]} />
        ) : (
          <p className="muted">{regions.length ? "Chọn một vùng để sửa." : "Chưa có vùng nào. Kéo chuột trên ảnh để vẽ vùng chứa chữ."}</p>
        )}
      </aside>
      {visible && <UndoToast />}
    </section>
  );
}
