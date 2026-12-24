import { pageState, resetPageState, setPageState } from "../../lib/pageState";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { loadProfiles } from "../page/pageController";
import { ProfileSettings } from "./ProfileSettings";
import { applyDraft, draftFrom } from "./draft";

const profile = {
  id: "p1", name: "Default", never_translate: ["Zorvath"], glossary: { Mana: "Mana" }, translator_provider: "", translator_model: "",
  source_language: "en", context_lines: 2, poll_ms: 300, stable_ms: 400, fast_poll_ms: 100, source: "screen:1", regions: [{ id: "r1" }],
};

function mockApi(saved = profile) {
  const calls: { key: string; body: any }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => {
      const key = `${init?.method ?? "GET"} ${path}`;
      calls.push({ key, body: init?.body ? JSON.parse(String(init.body)) : undefined });
      if (path === "/api/profile") return new Response(JSON.stringify(saved));
      if (path === "/api/profiles") return new Response(JSON.stringify({ languages: [{ code: "en", title: "English" }] }));
      if (path === "/api/engines") return new Response(JSON.stringify({ translators: [{ name: "gemini", configured: true, local: false }], entries: [] }));
      if (path === "/api/sources") return new Response(JSON.stringify({ sources: [], engines: { windows: true, rapidocr: true } }));
      if (path === "/api/regions") return new Response("[]");
      if (path === "/api/capture") return new Response(JSON.stringify({ running: false, frame: null }));
      return new Response("{}");
    }),
  );
  return calls;
}

const openTab = (name: "glossary" | "advanced") => act(() => setPageState("sub", name));

describe("draft", () => {
  it("keeps the regions and source of the freshly saved profile", () => {
    const { body } = applyDraft({ ...profile, regions: [{ id: "new" }] }, draftFrom(profile));
    expect(body.regions).toEqual([{ id: "new" }]);
    expect("id" in body).toBe(false);
  });

  it("names the wrong value", () => {
    expect(() => applyDraft(profile, { ...draftFrom(profile), poll: "50" })).toThrow("Thời gian quét phải là số nguyên từ 100 đến 2000");
    expect(() => applyDraft(profile, { ...draftFrom(profile), name: " " })).toThrow("Tên profile");
  });
});

describe("ProfileSettings", () => {
  it("shows nothing on the regions tab and the forms on the others", async () => {
    mockApi();
    const { container } = render(<ProfileSettings />);
    await waitFor(() => expect(fetch).toHaveBeenCalledTimes(3));
    expect(container.textContent).toBe("");
    openTab("glossary");
    expect(await screen.findByLabelText("Từ điển")).toBeTruthy();
    openTab("advanced");
    expect(await screen.findByDisplayValue("Default")).toBeTruthy();
  });

  it("saves the edits on top of the freshly read profile and tells the page", async () => {
    const calls = mockApi();
    render(<ProfileSettings />);
    openTab("glossary");
    const never = (await screen.findByLabelText("Từ không bao giờ dịch")) as HTMLTextAreaElement;
    fireEvent.change(never, { target: { value: "Zorvath\nKel" } });
    await userEvent.setup().click(screen.getByRole("button", { name: "Lưu" }));
    await waitFor(() => expect(pageState().profileVersion).toBe(1));
    const put = calls.find((c) => c.key === "PUT /api/profiles/p1");
    expect(put?.body.never_translate).toEqual(["Zorvath", "Kel"]);
    expect(put?.body.regions).toEqual([{ id: "r1" }]);
    expect(screen.getByRole("status").textContent).toBe("Đã lưu.");
  });

  it("warns when a glossary term is also never translated", async () => {
    mockApi();
    render(<ProfileSettings />);
    openTab("glossary");
    fireEvent.change(await screen.findByLabelText("Từ điển"), { target: { value: "zorvath = X" } });
    await userEvent.setup().click(screen.getByRole("button", { name: "Lưu" }));
    expect((await screen.findByRole("status")).textContent).toContain("“zorvath”");
  });

  it("does not call the server when a value is wrong", async () => {
    const calls = mockApi();
    render(<ProfileSettings />);
    openTab("advanced");
    fireEvent.change(await screen.findByDisplayValue("2"), { target: { value: "99" } });
    await userEvent.setup().click(screen.getByRole("button", { name: "Lưu" }));
    expect((await screen.findByRole("status")).textContent).toContain("Ngữ cảnh");
    expect(calls.some((c) => c.key.startsWith("PUT"))).toBe(false);
  });

  it("copies and deletes the profile after asking", async () => {
    mockApi();
    const prompt = vi.spyOn(window, "prompt").mockReturnValue(null);
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    await loadProfiles();
    render(<ProfileSettings />);
    openTab("advanced");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Nhân bản" }));
    await user.click(screen.getByRole("button", { name: "Xóa profile" }));
    expect(prompt).toHaveBeenCalledWith("Tên profile:", "Default (bản sao)");
    expect(confirm).toHaveBeenCalledWith("Xóa profile “Default”?");
  });
});
afterEach(resetPageState);
