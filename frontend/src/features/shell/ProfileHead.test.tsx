import { pageState, resetPageState, sendNote, setPageState } from "../../lib/pageState";
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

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
  it("shows the name, follows the open tab and opens another", async () => {
    mockApi();
    render(<ProfileHead />);
    expect(await screen.findByRole("heading", { name: "Game A" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Vùng đọc" }).getAttribute("aria-selected")).toBe("true");
    act(() => setPageState("sub", "advanced"));
    expect(screen.getByRole("button", { name: "Nâng cao" }).getAttribute("aria-selected")).toBe("true");
    await userEvent.setup().click(screen.getByRole("button", { name: "Từ điển" }));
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
    await screen.findByRole("heading");
    act(() => sendNote("Không chuyển được profile."));
    expect(screen.getByRole("status").textContent).toBe("Không chuyển được profile.");
  });
});
afterEach(resetPageState);
