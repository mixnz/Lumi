import { Badge, Button } from "../../components/ui";
import type { ComponentItem } from "../../lib/types";

const STATE_TEXT = { missing: "Chưa cài", installing: "Đang tải…", ready: "Đã cài", failed: "Lỗi" } as const;

export function formatSize(megabytes: number): string {
  return megabytes >= 1024 ? (megabytes / 1024).toFixed(1) + " GB" : megabytes + " MB";
}

export function ComponentRow({ item, onInstall, onRemove }: { item: ComponentItem; onInstall: () => void; onRemove: () => void }) {
  const progress = item.state === "installing" ? ` ${Math.round(item.progress * 100)}%` : "";
  return (
    <tr>
      <td>
        <strong>{item.title}</strong>
        <div className="hint-line">{item.description}</div>
      </td>
      <td>{formatSize(item.size_mb)}</td>
      <td>
        <Badge kind={item.state === "ready" ? "ok" : ""}>{STATE_TEXT[item.state] + progress}</Badge>
        {item.error && <div className="hint-line">{item.error}</div>}
      </td>
      <td>
        {item.state === "ready" ? (
          <Button onClick={onRemove}>Gỡ</Button>
        ) : (
          <Button onClick={onInstall} disabled={item.state === "installing"}>
            {item.state === "failed" ? "Thử lại" : "Tải về và cài"}
          </Button>
        )}
      </td>
    </tr>
  );
}
