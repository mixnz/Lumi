import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { OverlayCard } from "./OverlayCard";

describe("OverlayCard", () => {
  it("saves the values as the API names them", async () => {
    const fetchMock = vi.fn(async (_path: string, init?: RequestInit) =>
      new Response(JSON.stringify(init?.method === "PUT" ? {} : { enabled: false, font_size: 30, background: 60, offset: 0 })));
    vi.stubGlobal("fetch", fetchMock);
    render(<OverlayCard />);
    const font = await screen.findByDisplayValue("30");
    fireEvent.change(font, { target: { value: "40" } });
    await userEvent.setup().click(screen.getByRole("button", { name: "Lưu" }));
    await waitFor(() => expect(fetchMock.mock.calls.some(([, init]) => init?.method === "PUT")).toBe(true));
    const put = fetchMock.mock.calls.find(([, init]) => init?.method === "PUT");
    expect(JSON.parse(String(put?.[1]?.body))).toEqual({ enabled: false, font_size: 40, background: 60, offset: 0 });
  });

  it("names the field that is out of range", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ enabled: false, font_size: 30, background: 60, offset: 0 }))));
    render(<OverlayCard />);
    fireEvent.change(await screen.findByDisplayValue("30"), { target: { value: "5" } });
    await userEvent.setup().click(screen.getByRole("button", { name: "Lưu" }));
    expect((await screen.findByRole("status")).textContent).toContain("Cỡ chữ");
  });
});
