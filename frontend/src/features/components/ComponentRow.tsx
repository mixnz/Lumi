import { Badge, Button, SettingRow } from "../../components/ui";
import type { ComponentItem } from "../../lib/types";

const STATE_TEXT = { missing: "Chưa cài", installing: "Đang tải…", ready: "Đã cài", failed: "Lỗi" } as const;

export function formatSize(megabytes: number): string {
  return megabytes >= 1024 ? (megabytes / 1024).toFixed(1) + " GB" : megabytes + " MB";
}

export function ComponentRow({ item, onInstall, onRemove }: { item: ComponentItem; onInstall: () => void; onRemove: () => void }) {
  const progress = item.state === "installing" ? ` ${Math.round(item.progress * 100)}%` : "";
  return (
    <SettingRow
      label={item.title}
      description={
        <>
          {item.description}
          {item.error && <span className="field-error"> {item.error}</span>}
        </>
      }
    >
      <span className="muted small">{formatSize(item.size_mb)}</span>
      <Badge kind={item.state === "ready" ? "ok" : item.state === "failed" ? "bad" : ""}>{STATE_TEXT[item.state] + progress}</Badge>
      {item.state === "ready" ? (
        <Button variant="danger" onClick={onRemove}>
          Gỡ
        </Button>
      ) : (
        <Button onClick={onInstall} disabled={item.state === "installing"}>
          {item.state === "failed" ? "Thử lại" : "Tải về và cài"}
        </Button>
      )}
    </SettingRow>
  );
}
