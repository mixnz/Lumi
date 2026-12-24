import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { OverlayCard } from "./OverlayCard";

function mockApi(enabled: boolean) {
  const puts: unknown[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (_path: string, init?: RequestInit) => {
      if (init?.method === "PUT") puts.push(JSON.parse(String(init.body)));
      return new Response(JSON.stringify({ enabled, font_size: 30, background: 60, offset: 0 }));
    }),
  );
  return puts;
}

describe("OverlayCard", () => {
  it("shows the numbers only when on, and switching saves at once", async () => {
    const puts = mockApi(false);
    render(<OverlayCard />);
    expect(screen.queryByLabelText("Cỡ chữ")).toBeNull();
    await userEvent.setup().click(await screen.findByRole("switch", { name: "Phụ đề đè lên game" }));
    expect(await screen.findByLabelText("Cỡ chữ")).toBeTruthy();
    await waitFor(() => expect(puts).toEqual([{ enabled: true, font_size: 30, background: 60, offset: 0 }]));
  });

  it("saves a number when the field is left", async () => {
    const puts = mockApi(true);
    render(<OverlayCard />);
    const font = await screen.findByDisplayValue("30");
    fireEvent.change(font, { target: { value: "40" } });
    fireEvent.blur(font);
    await waitFor(() => expect(puts).toEqual([{ enabled: true, font_size: 40, background: 60, offset: 0 }]));
  });

  it("sends nothing for a number out of range and names it", async () => {
    const puts = mockApi(true);
    render(<OverlayCard />);
    const font = await screen.findByDisplayValue("30");
    fireEvent.change(font, { target: { value: "5" } });
    fireEvent.blur(font);
    expect((await screen.findByRole("alert")).textContent).toContain("Cỡ chữ");
    expect((font as HTMLInputElement).value).toBe("5");
    expect(puts).toEqual([]);
  });
});
