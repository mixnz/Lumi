import { Button, Select } from "../../components/ui";
import { useWatch } from "../shell/useWatch";
import { capture } from "./captureController";
import { sourceLabel } from "./types";
import { useCapture } from "./useCapture";

/** The screen or window to read (a window only for sound), and a button that looks for new windows. */
export function SourcePicker() {
  const { sourceId, capturing } = useCapture();
  const { watching } = useWatch();
  const sources = capture.offered();
  return (
    <>
      <Select
        aria-label="Nguồn"
        options={[...(sourceId ? [] : [{ value: "", label: "— Chọn nguồn —" }]), ...sources.map((source) => ({ value: source.id, label: sourceLabel(source) }))]}
        value={sourceId}
        disabled={capturing || watching}
        onChange={(event) => void capture.chooseSource(event.target.value)}
      />
      <Button icon="refresh" aria-label="Làm mới danh sách nguồn" title="Làm mới danh sách nguồn" onClick={() => void capture.loadSources()} />
    </>
  );
}
