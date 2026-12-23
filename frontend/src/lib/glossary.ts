/** "English = Tiếng Việt" lines to a map; throws an Error naming the bad line. */
export function parseGlossary(text: string): Record<string, string> {
  const glossary: Record<string, string> = {};
  text.split("\n").forEach((line, index) => {
    if (!line.trim()) return;
    const at = line.indexOf("=");
    if (at < 1 || !line.slice(at + 1).trim()) throw new Error(`Dòng ${index + 1} cần dạng: English = Tiếng Việt`);
    glossary[line.slice(0, at).trim()] = line.slice(at + 1).trim();
  });
  return glossary;
}

export function glossaryText(glossary: Record<string, string>): string {
  return Object.entries(glossary)
    .map(([term, target]) => `${term} = ${target}`)
    .join("\n");
}

/** One non-empty trimmed entry per line. */
export function lines(text: string): string[] {
  return text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
}

/** Glossary terms that are also in the never-translate list (any case): the never-translate list wins. */
export function clashingTerms(glossary: Record<string, string>, never: string[]): string[] {
  const set = new Set(never.map((word) => word.toLowerCase()));
  return Object.keys(glossary).filter((term) => set.has(term.toLowerCase()));
}
