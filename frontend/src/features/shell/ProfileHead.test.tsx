import { pageState, resetPageState, sendNote, setPageState } from "../../lib/pageState";
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { switchProfile } from "../page/pageController";
import { ProfileHead } from "./ProfileHead";

function mockApi(startupError?: string) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) => {
      if (path === "/api/profile") return new Response(JSON.stringify({ name: "Game A" }));
      return new Response(JSON.stringify({ engine: {}, profiles: [], profile: startupError ? { startup_error: startupError } : {} }));
    }),
  );
}

describe("ProfileHead", () => {
  it("follows the open tab and opens another", async () => {
    mockApi();
    render(<ProfileHead />);
    expect(screen.getByRole("tab", { name: "Vùng đọc" }).getAttribute("aria-selected")).toBe("true");
    act(() => setPageState("sub", "custom"));
    expect(screen.getByRole("tab", { name: "Tùy chỉnh" }).getAttribute("aria-selected")).toBe("true");
    await userEvent.setup().click(screen.getByRole("tab", { name: "Từ điển" }));
    expect(pageState().sub).toBe("glossary");
  });

  it("explains a provider that cannot be used", async () => {
    mockApi("no key");
    render(<ProfileHead />);
    expect(await screen.findByText(/no key/)).toBeTruthy();
  });

  it("shows a note sent by the page", async () => {
    mockApi();
    render(<ProfileHead />);
    act(() => sendNote("Không chuyển được profile."));
    expect(screen.getByRole("status").textContent).toBe("Không chuyển được profile.");
  });
});

/** A page with two profiles; the server refuses to activate "bad". */
function mockSwitching(startupError?: string) {
  const routes: Record<string, unknown> = {
    "/api/profiles": { active: "a" },
    "/api/profile": { name: "Game A", source: "" },
    "/api/status": { engine: {}, profiles: [], profile: startupError ? { startup_error: startupError } : {} },
    "/api/watch": { watching: false },
    "/api/regions": [],
    "/api/sources": { sources: [], engines: { windows: true, rapidocr: true } },
    "/api/capture": { running: false, frame: null },
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string) => {
      if (path === "/api/profiles/bad/activate") return new Response(JSON.stringify({ detail: "Không có khóa." }), { status: 400 });
      return new Response(JSON.stringify(routes[path] ?? {}));
    }),
  );
}

const settle = () => act(() => new Promise<void>((resolve) => setTimeout(resolve, 20)));

describe("ProfileHead after a switch", () => {
  it("keeps the reason a profile could not be switched to, beside the startup warning", async () => {
    mockSwitching("no key");
    render(<ProfileHead />);
    await screen.findByText(/no key/);
    await act(() => switchProfile("bad"));
    await settle(); // the head reads the profile again after the switch
    expect(screen.getByRole("status").textContent).toBe("Không có khóa.");
    expect(screen.getByRole("alert").textContent).toContain("no key");
  });

  it("drops that reason at the next switch", async () => {
    mockSwitching();
    render(<ProfileHead />);
    await act(() => switchProfile("bad"));
    await settle();
    await act(() => switchProfile("b"));
    await settle();
    expect(screen.getByRole("status").textContent).toBe("");
  });
});
afterEach(resetPageState);
