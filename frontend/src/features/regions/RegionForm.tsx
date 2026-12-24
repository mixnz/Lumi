import { useEffect, useState } from "react";

import { Button, Field, Segmented, Select } from "../../components/ui";
import type { Option } from "../../components/ui";
import { api } from "../../lib/api";
import { capture } from "./captureController";
import type { EngineAvailability, OcrResult, Region } from "./types";

const MODES = [
  { value: "auto" as const, label: "Tự động" },
  { value: "manual" as const, label: "Khi bấm phím" },
];
const ACTIONS = [
  { value: "speak" as const, label: "Phụ đề + giọng" },
  { value: "subtitle" as const, label: "Chỉ phụ đề" },
];

/** Only OCR engines that are installed are offered, plus the one the region already uses. */
export function engineOptions(engines: EngineAvailability, current: string): Option[] {
  return [
    { value: "rapidocr", label: "RapidOCR" },
    { value: "windows", label: "Windows OCR" },
  ].flatMap((option) => {
    const missing = engines[option.value as keyof EngineAvailability] === false;
    if (missing && current !== option.value) return [];
    return [{ value: option.value, label: missing ? option.label + " (chưa cài)" : option.label }];
  });
}

/** The key that reads a manual region. */
function ScanKey() {
  const [key, setKey] = useState("");
  useEffect(() => {
    api<{ scan?: string }>("/api/hotkeys").then((data) => setKey(data.scan ?? ""), () => undefined);
  }, []);
  return <p className="muted small">{key ? "Đọc vùng: " + key : "Chưa gán phím đọc vùng (Thiết lập → Trên màn hình)."}</p>;
}

/** The selected region: its name, when and how it is read, a test that reads it once, and delete. */
export function RegionForm({ region, index, engines, result }: { region: Region; index: number; engines: EngineAvailability; result: OcrResult | undefined }) {
  const [name, setName] = useState(region.name);
  useEffect(() => setName(region.name), [region.name]);
  const change = (patch: Partial<Region>) => void capture.updateRegion(index, patch);
  const mode = region.mode ?? "auto";

  return (
    <div className="region-form">
      <Field label="Tên vùng">
        <input
          type="text"
          maxLength={40}
          value={name}
          onChange={(event) => setName(event.target.value)}
          onBlur={() => name !== region.name && change({ name })}
          onKeyDown={(event) => event.key === "Enter" && event.currentTarget.blur()}
        />
      </Field>
      <div className="field">
        <span className="field-label">Khi nào đọc</span>
        <Segmented label="Khi nào đọc" value={mode} options={MODES} onChange={(value) => change({ mode: value })} />
        {mode === "manual" && <ScanKey />}
      </div>
      <div className="field">
        <span className="field-label">Kết quả</span>
        <Segmented label="Kết quả" value={region.action} options={ACTIONS} onChange={(value) => change({ action: value })} />
      </div>
      <Field label="Bộ đọc chữ">
        <Select options={engineOptions(engines, region.engine)} value={region.engine} onChange={(event) => change({ engine: event.target.value as Region["engine"] })} />
      </Field>
      {result && <p className={result.bad ? "ocr-result bad" : "ocr-result"}>{result.text}</p>}
      <span className="sp" />
      <div className="panel-actions">
        <Button onClick={() => void capture.testOcr(index)} disabled={result?.text === "Đang đọc…"}>
          Đọc thử
        </Button>
        <Button variant="danger" icon="trash" onClick={() => void capture.removeRegion(index)}>
          Xóa
        </Button>
      </div>
    </div>
  );
}
