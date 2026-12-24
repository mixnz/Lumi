import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { pageState, resetPageState, setPageState } from "../../lib/pageState";
import { receiveServerState, resetServerState } from "../../lib/serverState";
import { stateWith } from "../../lib/testState";
import { loadProfiles } from "../page/pageController";
import { Header } from "./Header";
import { buildSteps } from "./steps";

vi.mock("../../lib/events", () => ({
  eventStream: () => ({ on: () => () => undefined, onReconnect: () => () => undefined, onStatus: (handler: (c: boolean) => void) => (handler(true), () => undefined) }),
}));

function mockApi(overrides: Record<string, unknown> = {}) {
  const calls: { key: string; body: any }[] = [];
  const routes: Record<string, unknown> = {
    "/api/profiles": { profiles: [{ id: "a", name: "Game A" }, { id: "b", name: "Game B" }], active: "a", languages: [] },
    "/api/profile": { id: "a", name: "Game A", source: "", regions: [] },
    "/api/watch": { watching: false },
    "/api/regions": [],
    "/api/capture": { running: false, frame: null },
    "/api/sources": { sources: [], engines: { windows: true, rapidocr: true } },
    "/api/engines": { translators: [], entries: [{ enabled: true, label: "Gemini 1" }] },
    "/api/status": { engine: { state: "ready", profile: "cpu-light", error: null }, profiles: ["cpu-light"] },
    ...overrides,
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => {
      calls.push({ key: `${init?.method ?? "GET"} ${path}`, body: init?.body ? JSON.parse(String(init.body)) : undefined });
      return new Response(JSON.stringify(routes[path] ?? { id: "new" }));
    }),
  );
  return calls;
}

afterEach(() => {
  resetPageState();
  resetServerState();
});

const sent = (calls: { key: string; body: any }[], key: string) => calls.find((c) => c.key === key);

async function openMenu() {
  const user = userEvent.setup();
  await user.click(await screen.findByRole("button", { name: "Game A" }));
  return user;
}

describe("buildSteps", () => {
  it("lists what is missing and where to fix it", () => {
    const base = { voiceReady: false, speechInstalled: true, translators: 0, regions: 0 };
    expect(buildSteps(base).map((s) => [s.done, s.action])).toEqual([
      [false, "open-voice"],
      [false, "open-translate"],
      [false, "open-regions"],
    ]);
    expect(buildSteps({ ...base, speechInstalled: false })[0].action).toBe("open-extra");
  });
});

describe("Header profile menu", () => {
  it("switches to the chosen profile", async () => {
    const calls = mockApi();
    render(<Header />);
    const user = await openMenu();
    await user.click(screen.getByRole("button", { name: "Game B" }));
    await waitFor(() => expect(sent(calls, "POST /api/profiles/b/activate")).toBeTruthy());
  });

  it("creates, copies and deletes after asking", async () => {
    const calls = mockApi();
    const prompt = vi.spyOn(window, "prompt").mockReturnValue(null);
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    await loadProfiles();
    render(<Header />);
    for (const name of ["Thêm profile", "Nhân bản", "Xóa profile"]) {
      const user = await openMenu();
      await user.click(screen.getByRole("button", { name }));
    }
    expect(prompt).toHaveBeenCalledWith("Tên profile:", "Profile mới");
    expect(prompt).toHaveBeenCalledWith("Tên profile:", "Game A (bản sao)");
    expect(confirm).toHaveBeenCalledWith("Xóa profile “Game A”?");
    expect(calls.some((c) => c.key.startsWith("DELETE /api/profiles"))).toBe(false);
  });

  it("renames on top of the freshly read profile", async () => {
    const calls = mockApi();
    vi.spyOn(window, "prompt").mockReturnValue("Tên mới");
    await loadProfiles();
    render(<Header />);
    const user = await openMenu();
    await user.click(screen.getByRole("button", { name: "Đổi tên" }));
    await waitFor(() => expect(sent(calls, "PUT /api/profiles/a")?.body).toEqual({ name: "Tên mới", source: "", regions: [] }));
  });

  it("asks before dropping unsaved glossary text", async () => {
    const calls = mockApi();
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    setPageState("glossaryDirty", true);
    render(<Header />);
    const user = await openMenu();
    await user.click(screen.getByRole("button", { name: "Game B" }));
    expect(confirm).toHaveBeenCalledWith("Từ điển chưa lưu. Đổi profile và bỏ phần đang sửa?");
    expect(sent(calls, "POST /api/profiles/b/activate")).toBeUndefined();
  });
});

describe("Header", () => {
  it("shows voice and translator, and opens their settings tab", async () => {
    mockApi();
    render(<Header />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Giọng CPU nhẹ" }));
    expect([pageState().view, pageState().settingsTab]).toEqual(["settings", "voice"]);
    await user.click(await screen.findByRole("button", { name: "Dịch Gemini 1" }));
    expect(pageState().settingsTab).toBe("translate");
  });

  it("lists the missing steps with a way to each, and reads facts again on a new revision", async () => {
    let entries: object[] = [];
    let regions: object[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (path: string) => {
        const routes: Record<string, unknown> = {
          "/api/status": { engine: { state: "ready", profile: "cpu-light", error: null }, profiles: [] },
          "/api/profile": { regions },
          "/api/profiles": { profiles: [], active: "" },
          "/api/engines": { translators: [], entries },
        };
        return new Response(JSON.stringify(routes[path] ?? {}));
      }),
    );
    receiveServerState(stateWith());
    render(<Header />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Còn 2 việc cần làm" }));
    await user.click(screen.getAllByRole("button", { name: "Mở" })[0]);
    expect(pageState().settingsTab).toBe("translate");

    entries = [{ enabled: true, label: "A" }];
    regions = [{}];
    act(() => receiveServerState(stateWith({ revision: "boot-1" })));
    expect(await screen.findByRole("button", { name: "Sẵn sàng" })).toBeTruthy();
  });

  it("turns into Stop while reading, and Start goes to the profile", async () => {
    mockApi();
    setPageState("view", "settings");
    render(<Header />);
    await userEvent.setup().click(screen.getByRole("button", { name: "Bắt đầu" }));
    await waitFor(() => expect(pageState().view).toBe("profile"));
    act(() => receiveServerState(stateWith({ watch: { watching: true, error: null } })));
    expect(await screen.findByRole("button", { name: "Dừng" })).toBeTruthy();
  });
});
