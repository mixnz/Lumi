import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { resetPageState } from "../../lib/pageState";
import { RegionEditor } from "./RegionEditor";
import { capture } from "./captureController";
import type { Region } from "./types";

const make = (name: string): Region => ({ name, x: 0.1, y: 0.1, w: 0.2, h: 0.2, action: "speak", engine: "rapidocr", mode: "auto" });

function mockApi(saved: Region[] = []) {
  const puts: Region[][] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => {
      if (path === "/api/regions" && init?.method === "PUT") {
        const body = JSON.parse(String(init.body));
        puts.push(body);
        return new Response(JSON.stringify(body));
      }
      if (path === "/api/regions") return new Response(JSON.stringify(saved));
      if (path === "/api/hotkeys") return new Response(JSON.stringify({ scan: "Ctrl+Alt+]" }));
      return new Response("{}");
    }),
  );
  return puts;
}

beforeAll(() => {
  HTMLCanvasElement.prototype.getContext = () => null;
  vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
});

beforeEach(() => {
  capture.set({ sources: [], sourceId: "", capturing: false, live: false, regions: [], selected: -1, ocr: {}, message: "", removed: null });
});
afterEach(() => {
  vi.useRealTimers();
  resetPageState();
});

const names = () => capture.getState().regions.map((r) => r.name);

describe("undoing a removed region", () => {
  it("puts it back where it was", async () => {
    mockApi();
    capture.set({ regions: [make("A"), make("B"), make("C")], selected: 1 });
    await capture.removeRegion(1);
    expect(names()).toEqual(["A", "C"]);
    await capture.undoRemove();
    expect(names()).toEqual(["A", "B", "C"]);
    expect(capture.getState().selected).toBe(1);
    expect(capture.getState().removed).toBeNull();
  });

  it("renames it when a newer region took its name", async () => {
    mockApi();
    capture.set({ regions: [make("Vùng 1"), make("Vùng 2")], selected: 1 });
    await capture.removeRegion(1);
    await capture.addRegion({ x: 0.5, y: 0.5, w: 0.1, h: 0.1 });
    await capture.undoRemove();
    expect(new Set(names()).size).toBe(3);
  });

  it("does nothing once ten regions exist", async () => {
    const puts = mockApi();
    const ten = Array.from({ length: 10 }, (_, i) => make("R" + i));
    capture.set({ regions: ten, removed: { region: make("X"), index: 0 } });
    await capture.undoRemove();
    expect(puts).toEqual([]);
  });

  it("is forgotten when another profile's regions are loaded, and the first one is selected", async () => {
    mockApi([make("Other")]);
    capture.set({ regions: [make("A")], selected: 0 });
    await capture.removeRegion(0);
    await capture.loadRegions();
    expect(capture.getState().removed).toBeNull();
    expect(capture.getState().selected).toBe(0);
  });
});

describe("the region panel", () => {
  it("shows the form of the selected region only, and a number selects another", async () => {
    mockApi();
    capture.set({ regions: [make("A"), make("B")], selected: 0 });
    render(<RegionEditor />);
    expect(screen.getAllByLabelText("Tên vùng")).toHaveLength(1);
    expect((screen.getByLabelText("Tên vùng") as HTMLInputElement).value).toBe("A");
    await userEvent.setup().click(screen.getByRole("button", { name: "Vùng 2: B" }));
    expect((screen.getByLabelText("Tên vùng") as HTMLInputElement).value).toBe("B");
  });

  it("saves the choices and shows the key of a manual region", async () => {
    const puts = mockApi();
    capture.set({ regions: [make("A")], selected: 0 });
    render(<RegionEditor />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("radio", { name: "Khi bấm phím" }));
    expect(puts[0][0].mode).toBe("manual");
    expect(await screen.findByText("Đọc vùng: Ctrl+Alt+]")).toBeTruthy();
    await user.click(screen.getByRole("radio", { name: "Chỉ phụ đề" }));
    expect(puts[1][0].action).toBe("subtitle");
    expect(screen.getByLabelText("Bộ đọc chữ")).toBeTruthy();
  });

  it("offers to undo for six seconds after the Delete key", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    mockApi();
    capture.set({ regions: [make("A")], selected: 0 });
    render(<RegionEditor />);
    act(() => void fireEvent.keyDown(document, { key: "Delete" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Hoàn tác" })).toBeTruthy());
    act(() => void vi.advanceTimersByTime(6100));
    expect(screen.queryByRole("button", { name: "Hoàn tác" })).toBeNull();
  });
});
