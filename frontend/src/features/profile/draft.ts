import { clashingTerms, glossaryText, lines, parseGlossary } from "../../lib/glossary";
import type { Profile } from "../../lib/types";
import { wholeNumber } from "../../lib/validate";

/** What the profile forms hold while being edited: everything as the text typed. */
export interface Draft {
  name: string;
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

export function draftFrom(profile: Profile): Draft {
  return {
    name: profile.name,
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

/**
 * The saved profile with the draft's values on top. Starts from a freshly read profile because the regions
 * and the source are saved by other parts of the page. Throws an Error with the reason when a value is wrong.
 */
export function applyDraft(saved: Profile, draft: Draft): { body: Omit<Profile, "id">; clash: string[] } {
  if (!draft.name.trim()) throw new Error("Tên profile phải có từ 1 đến 40 ký tự.");
  const glossary = parseGlossary(draft.glossary);
  const never = lines(draft.never);
  const { id: _id, ...rest } = saved;
  return {
    body: {
      ...rest,
      name: draft.name,
      never_translate: never,
      glossary,
      translator_provider: draft.provider.trim(),
      translator_model: draft.model.trim(),
      source_language: draft.language,
      context_lines: wholeNumber(draft.context, "Ngữ cảnh", 0, 10),
      poll_ms: wholeNumber(draft.poll, "Thời gian quét", 100, 2000),
      stable_ms: wholeNumber(draft.stable, "Thời gian chờ ổn định", 100, 3000),
      fast_poll_ms: wholeNumber(draft.fastPoll, "Thời gian quét nhanh", 50, 1000),
    },
    clash: clashingTerms(glossary, never),
  };
}

export function clashNotice(clash: string[]): string {
  return `Đã lưu. Lưu ý: “${clash.join("”, “")}” cũng nằm trong danh sách không dịch (không phân biệt hoa thường), nên được giữ nguyên và từ điển không áp dụng. Xóa từ đó khỏi danh sách không dịch nếu muốn dịch theo từ điển.`;
}
