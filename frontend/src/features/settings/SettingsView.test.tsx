import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { pageState, resetPageState, setPageState } from "../../lib/pageState";
import { SettingsView } from "./SettingsView";

vi.mock("../../lib/events", () => ({
  eventStream: () => ({ on: () => () => undefined, onReconnect: () => () => undefined, onStatus: () => () => undefined }),
}));

beforeEach(() => {
  const routes: Record<string, unknown> = {
    "/api/profiles": { profiles: [{ id: "a", name: "Game A" }], active: "a" },
    "/api/status": { engine: { state: "none", profile: null, error: null }, profiles: ["cpu-light"] },
    "/api/engines": { translators: [], entries: [] },
    "/api/components": { components: [] },
    "/api/speech-server": { paired: false, name: null, url: null, active: false },
    "/api/overlay": { enabled: false, font_size: 28, background: 70, offset: 0 },
    "/api/hotkeys": { cycle: "", scan: "", seconds: 4 },
    "/api/ducking": { enabled: true, level: 25 },
    "/api/cache": { entries: 0 },
    "/api/developer": { enabled: false },
  };
  vi.stubGlobal("fetch", vi.fn(async (path: string) => new Response(JSON.stringify(routes[path] ?? {}))));
});
afterEach(resetPageState);

describe("SettingsView", () => {
  it("shows the tab the page asks for and opens another", async () => {
    setPageState("settingsTab", "voice");
    const { container } = render(<SettingsView />);
    const panel = (id: string) => container.querySelector(`#settings-${id}`) as HTMLElement;
    expect(screen.getByRole("tab", { name: "Giọng đọc" }).getAttribute("aria-selected")).toBe("true");
    expect([panel("voice").hidden, panel("general").hidden]).toEqual([false, true]);
    await userEvent.setup().click(screen.getByRole("tab", { name: "Chung" }));
    expect(pageState().settingsTab).toBe("general");
    expect(panel("general").hidden).toBe(false);
  });

  it("goes back to the profile", async () => {
    setPageState("view", "settings");
    render(<SettingsView />);
    await userEvent.setup().click(await screen.findByRole("button", { name: "Game A" }));
    expect(pageState().view).toBe("profile");
  });
});
