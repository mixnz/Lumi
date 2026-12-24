import { CaptureController } from "./captureController";
import { findSavedSource, sourceKey } from "./types";
import type { Region, Source } from "./types";
import { resetPageState, pageState } from "../../lib/pageState";

const screen1: Source = { id: "monitor:1", kind: "monitor", title: "Main", width: 1920, height: 1080 };
const game: Source = { id: "hwnd:77", kind: "window", title: "Some Game - v1.2", width: 1280, height: 720 };

type Route = (body: any) => unknown;

function mockApi(routes: Record<string, Route | unknown>) {
  const calls: { key: string; body: any }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => {
      const key = `${init?.method ?? "GET"} ${path.split("?")[0]}`;
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      calls.push({ key, body });
      if (!(key in routes)) return new Response(JSON.stringify({ detail: "unexpected " + key }), { status: 500 });
      const answer = routes[key];
      const value = typeof answer === "function" ? (answer as Route)(body) : answer;
      if (value instanceof Response) return value;
      return new Response(JSON.stringify(value));
    }),
  );
  return calls;
}

afterEach(resetPageState);

describe("sources", () => {
  it("find a saved window by a part of its title", () => {
    expect(findSavedSource([screen1, game], "monitor:1")).toBe(screen1);
    expect(findSavedSource([screen1, game], sourceKey(game))).toBe(game);
    expect(findSavedSource([screen1, game], "window:Some Game")).toBe(game);
    expect(findSavedSource([screen1, game], "window:Other")).toBeUndefined();
    expect(findSavedSource([screen1, game], "")).toBeUndefined();
  });

  it("keep the chosen one when the list is loaded again", async () => {
    mockApi({ "GET /api/sources": { sources: [screen1, game], engines: { windows: true, rapidocr: true } } });
    const controller = new CaptureController();
    await controller.loadSources();
    expect(controller.getState().sourceId).toBe("monitor:1");
    controller.selectSavedSource("window:Some Game");
    await controller.loadSources();
    expect(controller.getState().sourceId).toBe("hwnd:77");
  });
});

describe("regions", () => {
  const box = { x: 0.1, y: 0.1, w: 0.3, h: 0.2 };

  it("add a region with the next name and the installed engine, and keep the server's answer", async () => {
    const calls = mockApi({ "PUT /api/regions": (body: Region[]) => body.map((r) => ({ ...r, name: r.name + "!" })) });
    const controller = new CaptureController();
    await controller.addRegion(box);
    const sent = calls.find((c) => c.key === "PUT /api/regions")?.body;
    expect(sent[0]).toMatchObject({ ...box, name: "Vùng 1", action: "speak", engine: "rapidocr" });
    expect(controller.getState().regions[0].name).toBe("Vùng 1!");
    expect(controller.getState().selected).toBe(0);
  });

  it("go back to the saved list when the save is refused", async () => {
    const saved = [{ ...box, name: "Saved", action: "speak", engine: "windows" }];
    mockApi({
      "PUT /api/regions": new Response(JSON.stringify({ detail: "Too many regions." }), { status: 400 }),
      "GET /api/regions": saved,
    });
    const controller = new CaptureController();
    await controller.addRegion(box);
    expect(controller.getState().message).toBe("Too many regions.");
    expect(controller.getState().regions).toEqual(saved);
  });

  it("remove the selected one and select nothing", async () => {
    mockApi({ "PUT /api/regions": (body: Region[]) => body });
    const controller = new CaptureController();
    await controller.addRegion(box);
    await controller.addRegion(box);
    await controller.removeRegion(0);
    expect(controller.getState().regions.map((r) => r.name)).toEqual(["Vùng 2"]);
    expect(controller.getState().selected).toBe(-1);
  });

  it("show the OCR result under the region", async () => {
    mockApi({ "PUT /api/regions": (body: Region[]) => body, "POST /api/ocr-test": { text: "Hello", ms: 42 } });
    const controller = new CaptureController();
    await controller.addRegion(box);
    await controller.testOcr(0);
    expect(controller.getState().ocr["Vùng 1"]).toEqual({ text: "Hello  · 42 ms", bad: false });
  });
});

describe("Start / Stop", () => {
  it("keeps the source free and asks for a region when there is none", async () => {
    const calls = mockApi({
      "GET /api/watch": { watching: false },
      "POST /api/capture": { running: true, frame: { width: 10, height: 10 } },
      "GET /api/capture": { running: true, frame: { width: 10, height: 10 } },
      "DELETE /api/capture": { running: false, frame: null },
      "GET /api/profile": { id: "p", source: "monitor:1" },
      "PUT /api/profiles/p": {},
    });
    const controller = new CaptureController();
    controller.set({ sources: [screen1], sourceId: "monitor:1" });
    const shown = vi.fn();
    await controller.runToggle(shown);
    expect(shown).toHaveBeenCalled();
    expect(calls.some((c) => c.key === "DELETE /api/capture")).toBe(true);
    expect(calls.some((c) => c.key === "POST /api/watch")).toBe(false);
    expect(controller.getState().message).toContain("vẽ ít nhất một vùng");
    expect(controller.getState().capturing).toBe(false);
  });

  it("start reading when there are regions, and say the capture is running", async () => {
    const calls = mockApi({
      "GET /api/watch": { watching: false },
      "POST /api/capture": { running: true, frame: { width: 640, height: 360 } },
      "GET /api/capture": { running: true, frame: { width: 640, height: 360 } },
      "GET /api/profile": { id: "p", source: "monitor:1" },
      "POST /api/watch": {},
    });
    const controller = new CaptureController();
    controller.set({ sources: [screen1], sourceId: "monitor:1", regions: [{ name: "A", x: 0, y: 0, w: 1, h: 1, action: "speak", engine: "windows" }] });
    await controller.runToggle(() => undefined);
    expect(calls.some((c) => c.key === "POST /api/watch")).toBe(true);
    expect(pageState().capture).toEqual({ running: true, frame: { width: 640, height: 360 } });
  });

  it("stop releases the source when reading", async () => {
    const calls = mockApi({
      "GET /api/watch": { watching: true },
      "DELETE /api/watch": {},
      "GET /api/capture": { running: false, frame: null },
    });
    await new CaptureController().runToggle(() => undefined);
    expect(calls.some((c) => c.key === "DELETE /api/watch")).toBe(true);
  });
});

describe("a saved window that was closed or opened again", () => {
  const reopened: Source = { ...game, id: "window:901" };
  const engines = { windows: true, rapidocr: true };
  const frame = { width: 10, height: 10 };
  const region = { name: "A", x: 0, y: 0, w: 1, h: 1, action: "speak", engine: "windows" } as const;

  it("is not replaced by the first screen while the window is not there", async () => {
    const calls = mockApi({ "GET /api/sources": { sources: [screen1], engines } });
    const controller = new CaptureController();
    await controller.loadSources();
    controller.selectSavedSource("window:Some Game");
    await controller.loadSources();
    expect(controller.getState().sourceId).toBe("");
    expect(controller.getState().message).toContain("Some Game");
    controller.setVisible(true);
    expect(calls.some((c) => c.key === "POST /api/capture/snapshot")).toBe(false);
  });

  it("is found again by its title when Start is pressed", async () => {
    const calls = mockApi({
      "GET /api/watch": { watching: false },
      "GET /api/sources": { sources: [screen1, reopened], engines },
      "POST /api/capture": { running: true, frame },
      "GET /api/capture": { running: true, frame },
      "GET /api/profile": { id: "p", source: "window:Some Game - v1.2" },
      "POST /api/watch": {},
    });
    const controller = new CaptureController();
    controller.set({ sources: [screen1, game], sourceId: game.id, regions: [region] });
    controller.selectSavedSource("window:Some Game - v1.2");
    await controller.runToggle(() => undefined);
    expect(calls.find((c) => c.key === "POST /api/capture")?.body).toEqual({ source_id: "window:901" });
  });

  it("stops Start with a message while it is still closed", async () => {
    const calls = mockApi({ "GET /api/watch": { watching: false }, "GET /api/sources": { sources: [screen1], engines } });
    const controller = new CaptureController();
    controller.set({ sources: [screen1, game], sourceId: game.id, regions: [region] });
    controller.selectSavedSource("window:Some Game");
    await controller.runToggle(() => undefined);
    expect(calls.some((c) => c.key === "POST /api/capture")).toBe(false);
    expect(controller.getState().message).toContain("Some Game");
  });
});
