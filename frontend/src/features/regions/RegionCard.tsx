import { useEffect, useState } from "react";

import { Button, Select } from "../../components/ui";
import type { Option } from "../../components/ui";
import { capture } from "./captureController";
import type { EngineAvailability, OcrResult, Region } from "./types";

const MODES: Option[] = [
  { value: "auto", label: "Tự động" },
  { value: "manual", label: "Bấm phím" },
];
const ACTIONS: Option[] = [
  { value: "speak", label: "Phụ đề + đọc" },
  { value: "subtitle", label: "Chỉ phụ đề" },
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

/** One region: name, mode, action, OCR engine, delete and a test that reads it once. */
export function RegionCard({
  region,
  index,
  selected,
  engines,
  result,
}: {
  region: Region;
  index: number;
  selected: boolean;
  engines: EngineAvailability;
  result: OcrResult | undefined;
}) {
  const [name, setName] = useState(region.name);
  useEffect(() => setName(region.name), [region.name]);
  const change = (patch: Partial<Region>) => void capture.updateRegion(index, patch);

  return (
    <div className={selected ? "region-card selected" : "region-card"} onClick={() => capture.select(index)}>
      <div className="region-line">
        <input
          type="text"
          maxLength={40}
          aria-label="Tên vùng"
          value={name}
          onChange={(event) => setName(event.target.value)}
          onBlur={() => name !== region.name && change({ name })}
          onKeyDown={(event) => event.key === "Enter" && event.currentTarget.blur()}
        />
        <Select
          className="mode"
          aria-label="Chế độ"
          title="Tự động: quét liên tục. Bấm phím: chỉ đọc khi bấm phím tắt (xem trang Thiết lập)."
          options={MODES}
          value={region.mode ?? "auto"}
          onChange={(event) => change({ mode: event.target.value as Region["mode"] })}
        />
        <Button onClick={() => void capture.removeRegion(index)}>Xóa</Button>
      </div>
      <div className="region-line">
        <Select aria-label="Hành động" options={ACTIONS} value={region.action} onChange={(event) => change({ action: event.target.value as Region["action"] })} />
        <Select aria-label="OCR" options={engineOptions(engines, region.engine)} value={region.engine} onChange={(event) => change({ engine: event.target.value as Region["engine"] })} />
        <Button onClick={() => void capture.testOcr(index)} disabled={result?.text === "Đang đọc…"}>
          Thử OCR
        </Button>
      </div>
      <span className={result?.bad ? "ocr-result bad" : "ocr-result"}>{result?.text}</span>
    </div>
  );
}
