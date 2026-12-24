import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { pageState, profileLoaded, resetPageState, setPageState } from "../../lib/pageState";
import { ProfileSettings } from "./ProfileSettings";
import { applyGlossary, customPatch, draftFrom } from "./draft";

const profile = {
  id: "p1", name: "Default", never_translate: ["Zorvath"], glossary: { Mana: "Mana" }, translator_provider: "", translator_model: "",
  source_language: "en", context_lines: 2, poll_ms: 300, stable_ms: 400, fast_poll_ms: 100, source: "screen:1", regions: [{ id: "r1" }],
};

/** A server that keeps what is saved, so a second save starts from the first one's result. */
function mockApi(initial: object = {}) {
  let saved: Record<string, unknown> = { ...profile, ...initial };
  const puts: any[] = [];
  const gets: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => {
      if (init?.method === "PUT") {
        const body = JSON.parse(String(init.body));
        puts.push(body);
        saved = { id: "p1", ...body };
        return new Response(JSON.stringify(saved));
      }
      gets.push(path);
      if (path === "/api/profile" || path === "/api/profiles/p1") return new Response(JSON.stringify(saved));
      if (path === "/api/profiles") return new Response(JSON.stringify({ languages: [{ code: "en", title: "English" }] }));
      if (path === "/api/engines") return new Response(JSON.stringify({ translators: [{ name: "gemini", configured: true, local: false }], entries: [] }));
      return new Response("{}");
    }),
  );
  return { puts, gets, saved: () => saved };
}

afterEach(resetPageState);

const openTab = (name: "glossary" | "custom" | "regions") => act(() => setPageState("sub", name));
const type = (field: HTMLElement, value: string) => fireEvent.change(field, { target: { value } });
const commit = (label: string, value: string) => {
  const field = screen.getByLabelText(label);
  type(field, value);
  fireEvent.blur(field);
};

describe("draft", () => {
  it("changes only the glossary fields", () => {
    const { body } = applyGlossary({ ...profile, regions: [{ id: "new" }], context_lines: 9 }, { ...draftFrom(profile), never: "Kel" });
    expect([body.regions, body.context_lines, body.never_translate]).toEqual([[{ id: "new" }], 9, ["Kel"]]);
    expect("id" in body).toBe(false);
  });

  it("turns one custom field into the profile's field, or says what is wrong", () => {
    expect(customPatch("poll", "250")).toEqual({ poll_ms: 250 });
    expect(customPatch("model", " m1 ")).toEqual({ translator_model: "m1" });
    expect(() => customPatch("poll", "50")).toThrow("Thời gian quét phải là số nguyên từ 100 đến 2000");
    expect(() => customPatch("context", "")).toThrow("Ngữ cảnh");
  });
});

describe("glossary tab", () => {
  it("saves on top of the freshly read profile and remembers it is saved", async () => {
    const server = mockApi();
    render(<ProfileSettings />);
    openTab("glossary");
    type(await screen.findByLabelText("Giữ nguyên, không dịch (mỗi dòng một từ hoặc cụm từ)"), "Zorvath\nKel");
    expect(pageState().glossaryDirty).toBe(true);
    await userEvent.setup().click(screen.getByRole("button", { name: "Lưu từ điển" }));
    await waitFor(() => expect(pageState().glossaryDirty).toBe(false));
    expect(server.puts[0].never_translate).toEqual(["Zorvath", "Kel"]);
    expect(server.puts[0].regions).toEqual([{ id: "r1" }]);
    expect(screen.getByRole("status").textContent).toBe("Đã lưu.");
  });

  it("warns when a glossary term is also never translated", async () => {
    mockApi();
    render(<ProfileSettings />);
    openTab("glossary");
    type(await screen.findByLabelText(/Luôn dịch thành/), "zorvath = X");
    await userEvent.setup().click(screen.getByRole("button", { name: "Lưu từ điển" }));
    await waitFor(() => expect(screen.getByRole("status").textContent).toContain("“zorvath”"));
  });

  it("keeps unsaved text when the same profile is read again or a custom field is saved", async () => {
    const server = mockApi();
    render(<ProfileSettings />);
    openTab("glossary");
    type(await screen.findByLabelText(/Giữ nguyên/), "Unsaved");
    openTab("custom");
    commit("Quét màn hình mỗi (ms)", "250");
    await waitFor(() => expect(server.puts).toHaveLength(1));
    expect(server.puts[0].never_translate).toEqual(["Zorvath"]);
    await act(async () => {
      profileLoaded();
      await new Promise((resolve) => setTimeout(resolve, 20));
    });
    openTab("glossary");
    expect((screen.getByLabelText(/Giữ nguyên/) as HTMLTextAreaElement).value).toBe("Unsaved");
    expect(pageState().glossaryDirty).toBe(true);
  });
});

describe("custom tab", () => {
  it("saves two quick changes, the second on top of the first", async () => {
    const server = mockApi();
    render(<ProfileSettings />);
    openTab("custom");
    await screen.findByLabelText("Quét màn hình mỗi (ms)");
    commit("Quét màn hình mỗi (ms)", "250");
    commit("Chờ chữ đứng yên (ms)", "500");
    await waitFor(() => expect(server.puts).toHaveLength(2));
    expect([server.saved().poll_ms, server.saved().stable_ms]).toEqual([250, 500]);
  });

  it("sends nothing for a wrong number, says why at the field and keeps what was typed", async () => {
    const server = mockApi();
    render(<ProfileSettings />);
    openTab("custom");
    commit(((await screen.findByLabelText("Số câu trước làm ngữ cảnh")), "Số câu trước làm ngữ cảnh"), "99");
    expect((await screen.findByRole("alert")).textContent).toContain("Ngữ cảnh");
    expect((screen.getByLabelText("Số câu trước làm ngữ cảnh") as HTMLInputElement).value).toBe("99");
    expect(server.puts).toEqual([]);
  });

  it("saves onto the profile that was edited, whichever is active by then", async () => {
    const server = mockApi();
    render(<ProfileSettings />);
    openTab("custom");
    await screen.findByLabelText("Quét màn hình mỗi (ms)");
    server.gets.length = 0;
    commit("Quét màn hình mỗi (ms)", "250");
    await waitFor(() => expect(server.puts).toHaveLength(1));
    expect(server.gets).toEqual(["/api/profiles/p1"]);
  });

  it("ends on the value shown when a field is changed back quickly", async () => {
    const server = mockApi();
    render(<ProfileSettings />);
    openTab("custom");
    await screen.findByLabelText("Quét màn hình mỗi (ms)");
    commit("Quét màn hình mỗi (ms)", "250");
    commit("Quét màn hình mỗi (ms)", "300");
    await waitFor(() => expect(server.puts).toHaveLength(2));
    expect(server.saved().poll_ms).toBe(300);
  });

  it("offers the model field even with no provider and no saved model", async () => {
    mockApi();
    setPageState("sub", "custom");
    render(<ProfileSettings />);
    expect(await screen.findByLabelText("Tên model")).toBeTruthy();
  });

  it("shows a saved model even without a chosen provider", async () => {
    mockApi({ translator_model: "my-model" });
    render(<ProfileSettings />);
    openTab("custom");
    expect(await screen.findByDisplayValue("my-model")).toBeTruthy();
  });

  it("offers the general setting first and saves a chosen provider at once", async () => {
    const server = mockApi();
    render(<ProfileSettings />);
    openTab("custom");
    const provider = (await screen.findByLabelText("Mô hình dịch cho profile này")) as HTMLSelectElement;
    expect(provider.selectedOptions[0].textContent).toBe("Theo thiết lập chung");
    await userEvent.setup().selectOptions(provider, "gemini");
    await waitFor(() => expect(server.puts[0]?.translator_provider).toBe("gemini"));
  });

  it("shows nothing on the regions tab", async () => {
    mockApi();
    const { container } = render(<ProfileSettings />);
    await waitFor(() => expect(fetch).toHaveBeenCalledTimes(3));
    expect(container.textContent).toBe("");
  });
});
