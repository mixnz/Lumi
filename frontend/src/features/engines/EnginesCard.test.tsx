import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { receiveServerState, resetServerState } from "../../lib/serverState";
import { stateWith } from "../../lib/testState";
import { EnginesCard, summary } from "./EnginesCard";

afterEach(resetServerState);

const translators = [{ name: "gemini", local: false, configured: true, default_model: "g-1" }];
const cloud = { id: "k1", kind: "cloud", label: "Gemini 1", provider: "gemini", model: "g-1", base_url: "", has_key: true, key_hint: "…abcd", enabled: false, cache: true };
const local = { id: "local:m", kind: "local", label: "Local", provider: "local", model: "m", base_url: "", has_key: false, key_hint: "", enabled: true, cache: false, state: "stopped", error: null };

function mockApi() {
  const calls: { key: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => {
      const key = `${init?.method ?? "GET"} ${path}`;
      calls.push({ key, body: init?.body ? JSON.parse(String(init.body)) : undefined });
      if (key === "PUT /api/engines/entries/k1") return new Response(JSON.stringify({ translators, entries: [{ ...cloud, enabled: true }, local], warning: null }));
      return new Response(JSON.stringify({ translators, entries: [cloud, local] }));
    }),
  );
  return calls;
}

describe("summary", () => {
  it("says how many rows translate", () => {
    expect(summary(0)).toContain("Chưa tick");
    expect(summary(1)).toBe("1 dòng đang dịch.");
    expect(summary(3)).toContain("3 dòng");
  });
});

describe("EnginesCard", () => {
  it("lists cloud and local rows", async () => {
    mockApi();
    render(<EnginesCard />);
    expect(await screen.findByDisplayValue("Gemini 1")).toBeTruthy();
    expect(screen.getByText("trên máy này")).toBeTruthy();
    expect(screen.getByText("Đang tắt")).toBeTruthy();
  });

  it("follows a local model from the server's state", async () => {
    const calls = mockApi();
    render(<EnginesCard />);
    await screen.findByText("Đang tắt");
    act(() => receiveServerState(stateWith({ local_models: [{ id: "m", state: "running", error: null }] })));
    expect(await screen.findByText("Đang chạy")).toBeTruthy();
    expect(calls.map((c) => c.key)).toEqual(["GET /api/engines"]);
  });

  it("switches a row on", async () => {
    const calls = mockApi();
    render(<EnginesCard />);
    await userEvent.setup().click(await screen.findByLabelText("Dùng để dịch: Gemini 1"));
    expect(calls.find((c) => c.key === "PUT /api/engines/entries/k1")?.body).toEqual({ enabled: true });
    expect(await screen.findByText(/^2 dòng đang dịch/)).toBeTruthy();
  });

  it("sends a new key only when one is typed", async () => {
    const calls = mockApi();
    const user = userEvent.setup();
    render(<EnginesCard />);
    const row = (await screen.findByDisplayValue("Gemini 1")).closest("tr") as HTMLElement;
    await user.click(within(row).getByRole("button", { name: "Lưu" }));
    await waitFor(() => expect(calls.some((c) => c.key.startsWith("PUT"))).toBe(true));
    expect(calls.find((c) => c.key.startsWith("PUT"))?.body).toEqual({ label: "Gemini 1", model: "g-1", base_url: "" });
  });
});
