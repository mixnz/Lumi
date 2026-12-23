export interface SubtitleEvent {
  english: string;
  vietnamese: string;
  error?: string | null;
}

export interface SkippedEvent {
  text: string;
  error: string;
}

export interface HistoryLine {
  text: string;
  className?: "vi-line" | "skipped";
}

export type HistoryItem = [HistoryLine, HistoryLine];

export const HISTORY_LIMIT = 50;

/** The big Vietnamese line and the small English one under it. */
export function subtitleLines(event: SubtitleEvent | null): { vi: string; en: string; failed: boolean } {
  if (!event) return { vi: "Chưa có câu nào.", en: "", failed: false };
  if (event.error) return { vi: "Không dịch được: " + event.error, en: event.english, failed: true };
  // a read-only language has no translation: one line only
  return { vi: event.vietnamese, en: event.english !== event.vietnamese ? event.english : "", failed: false };
}

export function subtitleHistory(event: SubtitleEvent): HistoryItem {
  if (event.error) return [{ text: event.english }, { text: "— " + event.error, className: "skipped" }];
  return [{ text: event.english }, { text: event.english === event.vietnamese ? "" : event.vietnamese, className: "vi-line" }];
}

export function skippedHistory(event: SkippedEvent): HistoryItem {
  return [{ text: "Không đọc được: " + event.text, className: "skipped" }, { text: event.error, className: "skipped" }];
}

/** The new item first, at most ``HISTORY_LIMIT`` kept. */
export function pushHistory(history: HistoryItem[], item: HistoryItem): HistoryItem[] {
  return [item, ...history].slice(0, HISTORY_LIMIT);
}
