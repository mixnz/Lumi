import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { resetPageState } from "../../lib/pageState";
import { RegionEditor } from "./RegionEditor";
import { RegionForm, engineOptions } from "./RegionForm";
import { capture } from "./captureController";

const region = { name: "Dialogue", x: 0.1, y: 0.6, w: 0.5, h: 0.2, action: "speak", engine: "rapidocr", mode: "auto" } as const;

function mockApi() {
  const puts: unknown[][] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => {
      if (path.startsWith("/api/regions") && init?.method === "PUT") {
        const body = JSON.parse(String(init.body));
        puts.push(body);
        return new Response(JSON.stringify(body));
      }
      if (path.startsWith("/api/capture/snapshot")) return new Response(JSON.stringify({ running: false, frame: { width: 100, height: 100 } }));
      if (path === "/api/watch") return new Response(JSON.stringify({ watching: false }));
      if (path === "/api/capture") return new Response(JSON.stringify({ running: false, frame: null }));
      return new Response("{}");
    }),
  );
  return puts;
}

beforeAll(() => {
  HTMLCanvasElement.prototype.getContext = () => null;
  HTMLCanvasElement.prototype.setPointerCapture = () => undefined;
  vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
});

beforeEach(() => {
  capture.set({ sources: [], sourceId: "", capturing: false, live: false, regions: [], selected: -1, ocr: {}, message: "", engines: { windows: true, rapidocr: true } });
});
afterEach(resetPageState);

function sizeCanvas(canvas: HTMLElement) {
  Object.defineProperty(canvas, "clientWidth", { value: 1000, configurable: true });
  Object.defineProperty(canvas, "clientHeight", { value: 500, configurable: true });
  canvas.getBoundingClientRect = () => ({ left: 0, top: 0, width: 1000, height: 500, right: 1000, bottom: 500, x: 0, y: 0, toJSON: () => ({}) });
}

describe("engineOptions", () => {
  it("offers only installed engines, plus the one in use marked as missing", () => {
    expect(engineOptions({ windows: true, rapidocr: false }, "windows").map((o) => o.value)).toEqual(["windows"]);
    expect(engineOptions({ windows: true, rapidocr: false }, "rapidocr")).toEqual([
      { value: "rapidocr", label: "RapidOCR (chưa cài)" },
      { value: "windows", label: "Windows OCR" },
    ]);
  });
});

describe("RegionForm engine choice", () => {
  const form = (language: string) => {
    vi.stubGlobal("fetch", vi.fn(async (path: string) => new Response(JSON.stringify(path === "/api/profile" ? { source_language: language } : {}))));
    return render(<RegionForm region={region} index={0} engines={{ windows: true, rapidocr: true }} result={undefined} />);
  };

  it("is offered for an English profile", async () => {
    form("en");
    expect(await screen.findByText("Bộ đọc chữ")).toBeTruthy();
  });

  it("is hidden for a Vietnamese profile", async () => {
    form("vi");
    await waitFor(() => expect(screen.queryByText("Bộ đọc chữ")).toBeNull());
  });
});

describe("RegionEditor", () => {
  it("draws a new region by dragging on empty space and saves it", async () => {
    const puts = mockApi();
    const { container } = render(<RegionEditor />);
    const canvas = container.querySelector("canvas") as HTMLCanvasElement;
    sizeCanvas(canvas);
    fireEvent.pointerDown(canvas, { clientX: 100, clientY: 50, pointerId: 1 });
    fireEvent.pointerMove(canvas, { clientX: 600, clientY: 250, pointerId: 1 });
    fireEvent.pointerUp(canvas, { clientX: 600, clientY: 250, pointerId: 1 });
    await waitFor(() => expect(puts.length).toBe(1));
    expect(puts[0]).toEqual([expect.objectContaining({ name: "Vùng 1", x: 0.1, y: 0.1, w: 0.5, h: 0.4 })]);
    expect(await screen.findByDisplayValue("Vùng 1")).toBeTruthy();
  });

  it("ignores a click that drags nothing", async () => {
    const puts = mockApi();
    const { container } = render(<RegionEditor />);
    const canvas = container.querySelector("canvas") as HTMLCanvasElement;
    sizeCanvas(canvas);
    fireEvent.pointerDown(canvas, { clientX: 100, clientY: 50, pointerId: 1 });
    fireEvent.pointerUp(canvas, { clientX: 100, clientY: 50, pointerId: 1 });
    expect(puts).toEqual([]);
  });

  it("moves a region by dragging its body", async () => {
    const puts = mockApi();
    capture.set({ regions: [{ ...region }] });
    const { container } = render(<RegionEditor />);
    const canvas = container.querySelector("canvas") as HTMLCanvasElement;
    sizeCanvas(canvas);
    fireEvent.pointerDown(canvas, { clientX: 300, clientY: 350, pointerId: 1 });
    fireEvent.pointerMove(canvas, { clientX: 400, clientY: 350, pointerId: 1 });
    fireEvent.pointerUp(canvas, { clientX: 400, clientY: 350, pointerId: 1 });
    await waitFor(() => expect(puts.length).toBe(1));
    expect((puts[0][0] as { x: number }).x).toBeCloseTo(0.2);
  });

  it("renames on blur and deletes with the Delete key", async () => {
    const puts = mockApi();
    capture.set({ regions: [{ ...region }], selected: 0 });
    render(<RegionEditor />);
    const name = screen.getByLabelText("Tên vùng");
    fireEvent.change(name, { target: { value: "Subtitle" } });
    fireEvent.blur(name);
    await waitFor(() => expect(puts.length).toBe(1));
    expect((puts[0][0] as { name: string }).name).toBe("Subtitle");
    (document.activeElement as HTMLElement | null)?.blur();
    act(() => void fireEvent.keyDown(document, { key: "Delete" }));
    await waitFor(() => expect(puts.length).toBe(2));
    expect(puts[1]).toEqual([]);
  });

  it("shows the OCR result and the live button label", async () => {
    mockApi();
    capture.set({ regions: [{ ...region }], ocr: { Dialogue: { text: "Hello", bad: false } }, live: true, selected: 0 });
    render(<RegionEditor />);
    expect(screen.getByText("Hello")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Dừng" })).toBeTruthy();
    await userEvent.setup().click(screen.getByRole("button", { name: "Xóa" }));
  });
});

describe("SourcePicker without a source", () => {
  it("shows that nothing is chosen instead of the first listed one", () => {
    mockApi();
    capture.set({ sources: [{ id: "monitor:1", kind: "monitor", title: "Main", width: 10, height: 10 }], sourceId: "" });
    render(<RegionEditor />);
    expect((screen.getByLabelText("Nguồn") as HTMLSelectElement).selectedOptions[0].textContent).toContain("Chọn nguồn");
  });
});
