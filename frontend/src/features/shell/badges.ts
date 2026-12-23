import type { Kind } from "../../components/ui";
import type { CaptureView } from "../../lib/pageState";
import type { WatchStatus } from "./useWatch";

export interface BadgeView {
  text: string;
  kind: Kind;
}

export function watchBadge(status: WatchStatus): BadgeView {
  if (status.error) return { text: "Lỗi OCR: " + status.error, kind: "bad" };
  return status.watching ? { text: "Đang đọc màn hình", kind: "ok" } : { text: "Không đọc", kind: "" };
}

export function captureBadge(capture: CaptureView | null): BadgeView {
  if (!capture?.running) return { text: "Chưa chụp", kind: "" };
  if (!capture.frame) return { text: "Đang chờ khung hình… (mở lại cửa sổ nếu đang thu nhỏ)", kind: "" };
  return { text: `Đang chụp ${capture.frame.width}×${capture.frame.height}`, kind: "ok" };
}

export function translatorBadge(count: number | null): BadgeView {
  if (count === null) return { text: "…", kind: "" };
  if (count === 0) return { text: "Chưa có engine dịch", kind: "bad" };
  return { text: "Dịch: " + (count > 1 ? `${count} mô hình luân phiên` : "1 mô hình"), kind: "ok" };
}

export interface SpeechStatus {
  state: string;
  waiting?: number;
  speed?: number;
}

export function speechBadge(status: SpeechStatus): BadgeView {
  if (status.state === "speaking") return { text: `Đang đọc · chờ ${status.waiting ?? 0} · ×${(status.speed ?? 1).toFixed(1)}`, kind: "ok" };
  return { text: "Rảnh", kind: "" };
}

export function connectionBadge(connected: boolean): BadgeView {
  return connected ? { text: "Đã kết nối", kind: "ok" } : { text: "Mất kết nối", kind: "bad" };
}
