import type { CaptureView } from "../../lib/pageState";
import type { WatchStatus } from "./useWatch";

export interface StatusInput {
  /** null until the first connection. */
  connected: boolean | null;
  watch: WatchStatus;
  engineError: string | null;
  /** Setup steps still to do; null while unknown. */
  pending: number | null;
  capture: CaptureView | null;
  /** What the active profile reads. */
  input?: "screen" | "audio";
}

export interface StatusView {
  text: string;
  tone: "ok" | "warn" | "bad" | "live" | "";
  detail?: string;
}

const CONNECTING: StatusView = { text: "Đang kết nối…", tone: "" };

/** The one sentence in the header; the most urgent thing wins. */
export function pageStatus({ connected, watch, engineError, pending, capture, input }: StatusInput): StatusView {
  if (connected === null) return CONNECTING;
  if (!connected) return { text: "Mất kết nối", tone: "bad" };
  const audio = input === "audio";
  if (watch.error) return { text: audio ? "Lỗi nghe" : "Lỗi OCR", tone: "bad", detail: watch.error };
  if (engineError) return { text: "Lỗi giọng đọc", tone: "bad", detail: engineError };
  const waiting: StatusView | null =
    capture?.running && !capture.frame ? { text: "Đang chờ khung hình…", tone: "warn", detail: "Mở lại cửa sổ nếu đang thu nhỏ." } : null;
  if (watch.watching) {
    if (audio) return { text: "Đang nghe", tone: "live" };
    if (waiting) return waiting;
    const size = capture?.frame ? { detail: `Đang chụp ${capture.frame.width}×${capture.frame.height}` } : {};
    return { text: "Đang đọc màn hình", tone: "live", ...size };
  }
  if (pending === null) return CONNECTING;
  if (pending > 0) return { text: `Còn ${pending} việc cần làm`, tone: "warn" };
  if (waiting) return waiting;
  return { text: "Sẵn sàng", tone: "ok" };
}
