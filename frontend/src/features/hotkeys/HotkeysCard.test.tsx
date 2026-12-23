import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import { HotkeysCard } from "./HotkeysCard";

function mockApi(initial: object) {
  const fetchMock = vi.fn(async (_path: string, init?: RequestInit) => {
    const body = init?.method === "PUT" ? JSON.parse(String(init.body)) : initial;
    return new Response(JSON.stringify({ errors: {}, ...body }), { status: 200 });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

describe("HotkeysCard", () => {
  it("saves a recorded combination together with the other values", async () => {
    const fetchMock = mockApi({ cycle: "Ctrl+Alt+[", scan: "Ctrl+Alt+]", seconds: 5 });
    render(<HotkeysCard />);
    const scan = (await screen.findByDisplayValue("Ctrl+Alt+]")) as HTMLInputElement;
    scan.focus();
    fireEvent.keyDown(scan, { code: "KeyK", key: "k", ctrlKey: true });
    await waitFor(() => expect(fetchMock.mock.calls.some(([, init]) => init?.method === "PUT")).toBe(true));
    const put = fetchMock.mock.calls.find(([, init]) => init?.method === "PUT");
    expect(JSON.parse(String(put?.[1]?.body))).toEqual({ cycle: "Ctrl+Alt+[", scan: "Ctrl+K", seconds: 5 });
  });

  it("clears a key with Backspace", async () => {
    const fetchMock = mockApi({ cycle: "Ctrl+Alt+[", scan: "", seconds: 5 });
    render(<HotkeysCard />);
    const cycle = (await screen.findByDisplayValue("Ctrl+Alt+[")) as HTMLInputElement;
    cycle.focus();
    fireEvent.keyDown(cycle, { code: "Backspace", key: "Backspace" });
    await waitFor(() => expect(fetchMock.mock.calls.some(([, init]) => init?.method === "PUT")).toBe(true));
    const put = fetchMock.mock.calls.find(([, init]) => init?.method === "PUT");
    expect(JSON.parse(String(put?.[1]?.body)).cycle).toBe("");
  });

  it("refuses a reading time out of range without calling the server", async () => {
    const fetchMock = mockApi({ cycle: "", scan: "", seconds: 5 });
    render(<HotkeysCard />);
    const seconds = await screen.findByDisplayValue("5");
    fireEvent.change(seconds, { target: { value: "99" } });
    fireEvent.blur(seconds);
    expect((await screen.findByRole("status")).textContent).toContain("từ 2 đến 15");
    expect(fetchMock.mock.calls.every(([, init]) => init?.method !== "PUT")).toBe(true);
  });
});
