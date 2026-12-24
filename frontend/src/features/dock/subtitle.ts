export interface SubtitleEvent {
  english: string;
  vietnamese: string;
  error?: string | null;
  line?: number | null;
}

/** Speech shown as it is heard (a profile with captions only); ``final`` once the line is complete. */
export interface CaptionEvent {
  text: string;
  final: boolean;
}

export interface SkippedEvent {
  text: string;
  error: string;
  line?: number | null;
}

/** English that has arrived; its translation and audio follow under the same number. */
export interface LineEvent {
  line: number;
  english: string;
}

export const HISTORY_LIMIT = 50;

/** One sentence: what was heard, its translation, and whether the voice is made. */
export interface HistoryRow {
  key: number;
  line?: number | null;
  en: string;
  vi: string;
  audio: boolean;
  note: string; // why it was not translated or not spoken
}

/** The big Vietnamese line and the small English one under it. */
export function subtitleLines(event: SubtitleEvent | null): { vi: string; en: string; failed: boolean } {
  if (!event) return { vi: "Chưa có câu nào.", en: "", failed: false };
  if (event.error) return { vi: "Không dịch được: " + event.error, en: event.english, failed: true };
  // a read-only language has no translation: one line only
  return { vi: event.vietnamese, en: event.english !== event.vietnamese ? event.english : "", failed: false };
}

let keys = 0;

/** The new row first, at most ``HISTORY_LIMIT`` kept. */
export function addRow(rows: HistoryRow[], fields: Partial<HistoryRow>): HistoryRow[] {
  return [{ key: ++keys, en: "", vi: "", audio: false, note: "", ...fields }, ...rows].slice(0, HISTORY_LIMIT);
}

/** Change the row of ``line``, in its place; a line without a row (the page joined late) gets one. */
export function updateRow(rows: HistoryRow[], line: number | null | undefined, fields: Partial<HistoryRow>): HistoryRow[] {
  const found = line != null && rows.some((row) => row.line === line);
  return found ? rows.map((row) => (row.line === line ? { ...row, ...fields } : row)) : addRow(rows, { line, ...fields });
}

export function withSubtitle(rows: HistoryRow[], event: SubtitleEvent): HistoryRow[] {
  const vi = event.error || event.english === event.vietnamese ? "" : event.vietnamese;
  return updateRow(rows, event.line, { en: event.english, vi, note: event.error ? "— " + event.error : "" });
}

export function withSkipped(rows: HistoryRow[], event: SkippedEvent): HistoryRow[] {
  // a line with no row of its own (the voice test) says what could not be read
  const known = event.line != null && rows.some((row) => row.line === event.line);
  return known ? updateRow(rows, event.line, { note: event.error }) : addRow(rows, { line: event.line, en: "Không đọc được: " + event.text, note: event.error });
}
