import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { ComponentsCard } from "./ComponentsCard";

const item = (state: string, extra = {}) => ({ id: "ocr", title: "OCR", description: "reads text", size_mb: 37, state, progress: 0.5, error: null, ...extra });

function mockApi(lists: object[][]) {
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => {
      calls.push(`${init?.method ?? "GET"} ${path}`);
      const components = path === "/api/components" && (init?.method ?? "GET") === "GET" ? (lists.length > 1 ? lists.shift() : lists[0]) : [];
      return new Response(JSON.stringify({ components }), { status: 200 });
    }),
  );
  return calls;
}

describe("ComponentsCard", () => {
  it("renders nothing when there is nothing to offer", async () => {
    mockApi([[]]);
    const { container } = render(<ComponentsCard />);
    await waitFor(() => expect(fetch).toHaveBeenCalled());
    expect(container.textContent).toBe("");
  });

  it("starts an install and shows the progress", async () => {
    const calls = mockApi([[item("missing")], [item("installing")], [item("installing")]]);
    render(<ComponentsCard />);
    await userEvent.setup().click(await screen.findByRole("button", { name: "Tải về và cài" }));
    expect(await screen.findByText("Đang tải… 50%")).toBeTruthy();
    expect(calls).toContain("POST /api/components/ocr/install");
  });

  it("tells the rest of the page when an install finishes", async () => {
    mockApi([[item("installing")], [item("ready")]]);
    const heard = vi.fn();
    window.addEventListener("lumi:components-changed", heard);
    render(<ComponentsCard />);
    expect(await screen.findByText("Đã cài", {}, { timeout: 3000 })).toBeTruthy();
    expect(heard).toHaveBeenCalled();
    expect(screen.getByRole("status").textContent).toBe("Đã cài xong.");
    window.removeEventListener("lumi:components-changed", heard);
  });

  it("asks before removing", async () => {
    const calls = mockApi([[item("ready")]]);
    vi.spyOn(window, "confirm").mockReturnValue(false);
    await (async () => {
      render(<ComponentsCard />);
      await userEvent.setup().click(await screen.findByRole("button", { name: "Gỡ" }));
    })();
    expect(calls.some((c) => c.startsWith("DELETE"))).toBe(false);
  });
});
