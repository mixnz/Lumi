import { Button, Select } from "../../components/ui";
import { capture } from "./captureController";
import { sourceLabel } from "./types";
import { useCapture } from "./useCapture";

/** The screen or window to read, and a button that looks for new windows. */
export function SourcePicker() {
  const { sources, sourceId, capturing } = useCapture();
  return (
    <div className="source-row">
      <Select
        aria-label="Nguồn"
        options={[...(sourceId ? [] : [{ value: "", label: "— Chọn nguồn —" }]), ...sources.map((source) => ({ value: source.id, label: sourceLabel(source) }))]}
        value={sourceId}
        disabled={capturing}
        onChange={(event) => void capture.chooseSource(event.target.value)}
      />
      <Button title="Làm mới danh sách" onClick={() => void capture.loadSources()}>
        ↻
      </Button>
    </div>
  );
}
