import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { Sidebar } from "./Sidebar";
import { TopBar } from "./TopBar";
import { captureBadge, speechBadge, translatorBadge, watchBadge } from "./badges";
import { buildSteps } from "./steps";

function mockApi(overrides: Record<string, unknown> = {}) {
  const routes: Record<string, unknown> = {
    "/api/profiles": { profiles: [{ id: "a", name: "Game A" }, { id: "b", name: "Game B" }], active: "a", languages: [] },
    "/api/watch": { watching: false, error: null },
    "/api/engines": { translators: [], entries: [{ enabled: true }, { enabled: true }] },
    "/api/status": { engine: { state: "ready", profile: "cpu-light", error: null }, profiles: ["cpu-light"] },
    ...overrides,
  };
  vi.stubGlobal("fetch", vi.fn(async (path: string) => new Response(JSON.stringify(routes[path] ?? {}))));
}

function hear(name: string): { calls: CustomEvent[] } {
  const calls: CustomEvent[] = [];
  window.addEventListener("lumi:" + name, (event) => calls.push(event as CustomEvent), { once: false });
  return { calls };
}

vi.mock("../../lib/events", () => ({
  eventStream: () => ({ on: () => () => undefined, onReconnect: () => () => undefined, onStatus: (handler: (c: boolean) => void) => (handler(true), () => undefined) }),
}));

describe("badges", () => {
  it("describe reading, capture, translators and speech", () => {
    expect(watchBadge({ watching: true, error: null })).toEqual({ text: "Đang đọc màn hình", kind: "ok" });
    expect(watchBadge({ watching: false, error: "boom" }).kind).toBe("bad");
    expect(captureBadge(null).text).toBe("Chưa chụp");
    expect(captureBadge({ running: true, frame: null }).text).toContain("Đang chờ khung hình");
    expect(captureBadge({ running: true, frame: { width: 1920, height: 1080 } }).text).toBe("Đang chụp 1920×1080");
    expect(translatorBadge(0).kind).toBe("bad");
    expect(translatorBadge(3).text).toBe("Dịch: 3 mô hình luân phiên");
    expect(speechBadge({ state: "speaking", waiting: 2, speed: 1.25 }).text).toBe("Đang đọc · chờ 2 · ×1.3");
  });
});

describe("buildSteps", () => {
  const base = { voiceReady: false, speechInstalled: true, translators: 0, regions: 0, settingsOpen: false };
  it("lists what is missing", () => {
    expect(buildSteps(base).map((s) => s.done)).toEqual([false, false, false]);
    expect(buildSteps({ ...base, speechInstalled: false })[0].text).toContain("Tải thành phần");
  });
  it("offers the profile button only from the settings view", () => {
    expect(buildSteps(base)[2].action).toBeUndefined();
    expect(buildSteps({ ...base, settingsOpen: true })[2].action).toBe("open-regions");
  });
});

describe("Sidebar", () => {
  it("marks the active profile and asks the page to open one", async () => {
    mockApi();
    const opened = hear("open-profile");
    render(<Sidebar />);
    const current = await screen.findByRole("button", { name: "Game A" });
    expect(current.getAttribute("aria-current")).toBe("true");
    await userEvent.setup().click(screen.getByRole("button", { name: "Game B" }));
    expect(opened.calls.at(-1)?.detail).toEqual({ id: "b" });
  });

  it("marks the settings entry instead when settings are open", async () => {
    mockApi();
    (window as any).lumiPage = { view: "settings" };
    render(<Sidebar />);
    expect((await screen.findByRole("button", { name: "Game A" })).getAttribute("aria-current")).toBeNull();
    expect(screen.getByRole("button", { name: /Thiết lập/ }).getAttribute("aria-current")).toBe("true");
    delete (window as any).lumiPage;
  });
});

describe("TopBar", () => {
  it("shows the Start button and the badges, and asks the page to toggle", async () => {
    mockApi();
    const toggled = hear("run-toggle");
    render(<TopBar />);
    expect(await screen.findByText("Dịch: 2 mô hình luân phiên")).toBeTruthy();
    expect(screen.getByText("Đã kết nối")).toBeTruthy();
    await userEvent.setup().click(screen.getByRole("button", { name: "▶ Bắt đầu" }));
    expect(toggled.calls.length).toBe(1);
  });

  it("turns into Stop while reading and follows capture changes", async () => {
    mockApi({ "/api/watch": { watching: true, error: null } });
    render(<TopBar />);
    expect(await screen.findByRole("button", { name: "■ Dừng" })).toBeTruthy();
    act(() => {
      (window as any).lumiPage = { capture: { running: true, frame: { width: 800, height: 600 } } };
      window.dispatchEvent(new CustomEvent("lumi:capture-changed"));
    });
    await waitFor(() => expect(screen.getByText("Đang chụp 800×600")).toBeTruthy());
    delete (window as any).lumiPage;
  });
});
