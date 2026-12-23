import { clashingTerms, glossaryText, lines, parseGlossary } from "./glossary";

describe("glossary", () => {
  it("round-trips terms", () => {
    const glossary = { Mana: "Mana", "Fire ball": "Cầu lửa" };
    expect(parseGlossary(glossaryText(glossary))).toEqual(glossary);
  });

  it("skips blank lines and names the bad one", () => {
    expect(parseGlossary("a = b\n\n")).toEqual({ a: "b" });
    expect(() => parseGlossary("a = b\nno equals")).toThrow("Dòng 2");
    expect(() => parseGlossary("= b")).toThrow("Dòng 1");
    expect(() => parseGlossary("a =  ")).toThrow("Dòng 1");
  });

  it("keeps an equals sign inside the target", () => {
    expect(parseGlossary("a = b = c")).toEqual({ a: "b = c" });
  });

  it("cleans the never-translate list", () => {
    expect(lines("  Zorvath \n\n Kel ")).toEqual(["Zorvath", "Kel"]);
  });

  it("finds terms in both lists ignoring case", () => {
    expect(clashingTerms({ Zorvath: "x", Mana: "y" }, ["zorvath"])).toEqual(["Zorvath"]);
  });
});
