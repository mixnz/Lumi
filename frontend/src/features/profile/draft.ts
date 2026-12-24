import { clashingTerms, glossaryText, lines, parseGlossary } from "../../lib/glossary";
import type { Profile } from "../../lib/types";
import { wholeNumber } from "../../lib/validate";

/** What the profile forms hold while being edited: everything as the text typed. */
export interface Draft {
  never: string;
  glossary: string;
  provider: string;
  model: string;
  language: string;
  context: string;
  poll: string;
  stable: string;
  fastPoll: string;
}

export type CustomKey = Exclude<keyof Draft, "never" | "glossary">;

export function draftFrom(profile: Profile): Draft {
  return {
    never: profile.never_translate.join("\n"),
    glossary: glossaryText(profile.glossary),
    provider: profile.translator_provider,
    model: profile.translator_model,
    language: profile.source_language,
    context: String(profile.context_lines),
    poll: String(profile.poll_ms),
    stable: String(profile.stable_ms),
    fastPoll: String(profile.fast_poll_ms),
  };
}

/** The saved profile with the draft's glossary on top; the other fields stay as saved. */
export function applyGlossary(saved: Profile, draft: Draft): { body: Omit<Profile, "id">; clash: string[] } {
  const glossary = parseGlossary(draft.glossary);
  const never = lines(draft.never);
  const { id: _id, ...rest } = saved;
  return { body: { ...rest, never_translate: never, glossary }, clash: clashingTerms(glossary, never) };
}

/** One custom field as the profile stores it. Throws an Error with the reason when the value is wrong. */
export function customPatch(key: CustomKey, value: string): Partial<Profile> {
  switch (key) {
    case "provider":
      return { translator_provider: value.trim() };
    case "model":
      return { translator_model: value.trim() };
    case "language":
      return { source_language: value };
    case "context":
      return { context_lines: wholeNumber(value, "Ngữ cảnh", 0, 10) };
    case "poll":
      return { poll_ms: wholeNumber(value, "Thời gian quét", 100, 2000) };
    case "stable":
      return { stable_ms: wholeNumber(value, "Thời gian chờ ổn định", 100, 3000) };
    case "fastPoll":
      return { fast_poll_ms: wholeNumber(value, "Thời gian quét nhanh", 50, 1000) };
  }
}

export function clashNotice(clash: string[]): string {
  return `Đã lưu. Lưu ý: “${clash.join("”, “")}” cũng nằm trong danh sách không dịch (không phân biệt hoa thường), nên được giữ nguyên và từ điển không áp dụng. Xóa từ đó khỏi danh sách không dịch nếu muốn dịch theo từ điển.`;
}
