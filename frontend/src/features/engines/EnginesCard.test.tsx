import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { receiveServerState, resetServerState } from "../../lib/serverState";
import { stateWith } from "../../lib/testState";
import { CacheCard } from "../cache/CacheCard";
import { EnginesCard } from "./EnginesCard";

afterEach(resetServerState);

const translators = [{ name: "gemini", local: false, configured: true, default_model: "g-1" }];
const cloud = { id: "k1", kind: "cloud", label: "Gemini 1", provider: "gemini", model: "g-1", base_url: "", has_key: true, key_hint: "…abcd", enabled: false, cache: true };
const local = { id: "local:m", kind: "local", label: "Local", provider: "local", model: "m", base_url: "", has_key: false, key_hint: "", enabled: false, cache: false, state: "stopped", error: null };

/** ``fail`` lists request keys the server refuses. */
function mockApi(entries: object[] = [cloud, local], fail: string[] = []) {
  const calls: { key: string; body: any }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => {
      const key = `${init?.method ?? "GET"} ${path}`;
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      calls.push({ key, body });
      if (fail.includes(key)) return new Response(JSON.stringify({ detail: "Không được." }), { status: 409 });
      if (path === "/api/cache") return new Response(JSON.stringify({ entries: 3 }));
      return new Response(JSON.stringify({ translators, entries }));
    }),
  );
  return calls;
}

const changes = (calls: { key: string; body: any }[]) => calls.filter((c) => !c.key.startsWith("GET"));
const user = () => userEvent.setup();

describe("EnginesCard", () => {
  it("lists one line per translator and says when none is on", async () => {
    mockApi();
    render(<EnginesCard />);
    expect(await screen.findByText("Gemini 1")).toBeTruthy();
    expect(screen.getByText("Đang tắt")).toBeTruthy();
    expect(screen.getByText(/Chưa bật mô hình nào/)).toBeTruthy();
    expect(screen.queryByLabelText("Khóa API")).toBeNull();
  });

  it("shows on the row what tells two keys apart, and how many are translating", async () => {
    mockApi([{ ...cloud, enabled: true }, { ...cloud, id: "k2", label: "Gemini 2", model: "", key_hint: "…wxyz", enabled: true }]);
    render(<EnginesCard />);
    expect(await screen.findByText("gemini · g-1 · khóa …abcd")).toBeTruthy();
    expect(screen.getByText("gemini · g-1 · khóa …wxyz")).toBeTruthy(); // no model of its own: the default one
    expect(screen.getByText("2 mô hình đang dịch, dùng luân phiên.")).toBeTruthy();
  });

  it("switches the cache on the row itself; a model of this PC has nothing else to edit", async () => {
    const calls = mockApi();
    render(<EnginesCard />);
    await user().click(await screen.findByRole("switch", { name: "Cache: Gemini 1" }));
    await waitFor(() => expect(changes(calls).map((c) => c.body)).toEqual([{ cache: false }]));
    expect(screen.getByRole("switch", { name: "Cache: Local" }).getAttribute("aria-checked")).toBe("false");
    expect(screen.getAllByRole("button", { name: "Sửa" })).toHaveLength(1);
  });

  it("warns that a model of this PC takes video memory", async () => {
    mockApi();
    render(<EnginesCard />);
    expect(await screen.findByText(/tốn thêm VRAM/)).toBeTruthy();
  });

  it("switches translating of a local model without touching its server", async () => {
    const calls = mockApi();
    render(<EnginesCard />);
    await user().click(await screen.findByRole("switch", { name: "Dùng để dịch: Local" }));
    await waitFor(() => expect(changes(calls).map((c) => c.key)).toEqual(["PUT /api/engines/entries/local%3Am"]));
    expect(changes(calls)[0].body).toEqual({ enabled: true });
  });

  it("starts the server of a local model on its own, and tests only a running one", async () => {
    const calls = mockApi([local]);
    render(<EnginesCard />);
    expect((await screen.findByRole("button", { name: "Thử" })).hasAttribute("disabled")).toBe(true);
    await user().click(screen.getByRole("button", { name: "Bật" }));
    await waitFor(() => expect(changes(calls).map((c) => c.key)).toEqual(["POST /api/local-llm/m"]));
    act(() => receiveServerState(stateWith({ local_models: [{ id: "m", state: "running", error: null }] })));
    expect(await screen.findByRole("button", { name: "Tắt" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Thử" }).hasAttribute("disabled")).toBe(false);
  });

  it("stops a running server even when it is not translating", async () => {
    const calls = mockApi([{ ...local, state: "running" }]);
    render(<EnginesCard />);
    await user().click(await screen.findByRole("button", { name: "Tắt" }));
    await waitFor(() => expect(changes(calls).map((c) => c.key)).toEqual(["DELETE /api/local-llm/m"]));
  });

  it("offers to run a failed server again and says why it did not start", async () => {
    mockApi([{ ...local, state: "failed", error: "Hết bộ nhớ." }], ["POST /api/local-llm/m"]);
    render(<EnginesCard />);
    await user().click(await screen.findByRole("button", { name: "Chạy lại" }));
    await waitFor(() => expect(screen.getByRole("status").textContent).toBe("Không được."));
    expect(screen.getByText("Hết bộ nhớ.")).toBeTruthy();
  });

  it("edits a row: a new key is sent only when typed", async () => {
    const calls = mockApi();
    render(<EnginesCard />);
    const person = user();
    await person.click((await screen.findAllByRole("button", { name: "Sửa" }))[0]);
    await person.click(screen.getByRole("button", { name: "Lưu" }));
    await waitFor(() => expect(changes(calls)).toHaveLength(1));
    expect(changes(calls)[0].body).toEqual({ label: "Gemini 1", model: "g-1", base_url: "" });
  });

  it("adds in a dialog that stays open until it worked", async () => {
    const calls = mockApi([], ["POST /api/engines/entries"]);
    render(<EnginesCard />);
    const person = user();
    await person.click(await screen.findByRole("button", { name: "Thêm mô hình" }));
    await person.type(screen.getByLabelText("Tên gọi"), "G2");
    await person.click(screen.getByRole("button", { name: "Thêm" }));
    await waitFor(() => expect(screen.getByRole("status").textContent).toBe("Không được."));
    expect(screen.getByRole("dialog")).toBeTruthy();
    expect(changes(calls)[0].body).toEqual({ provider: "gemini", label: "G2", api_key: "", model: "", base_url: "" });
  });
});

describe("CacheCard", () => {
  it("asks before clearing", async () => {
    const calls = mockApi();
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    render(<CacheCard />);
    await screen.findByText("3 câu đang được nhớ");
    await user().click(screen.getByRole("button", { name: "Xóa bộ nhớ…" }));
    expect(confirm).toHaveBeenCalled();
    expect(changes(calls)).toEqual([]);
  });
});
