import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { resetPageState, pageState, setPageState } from "../../lib/pageState";
import { pageStatus } from "../shell/status";
import { buildSteps } from "../shell/steps";
import { CaptureController, capture } from "./captureController";
import { RegionEditor } from "./RegionEditor";
import type { Source } from "./types";

const monitor: Source = { id: "monitor:1", kind: "monitor", title: "Main", width: 1920, height: 1080 };
const video: Source = { id: "window:7", kind: "window", title: "A video", width: 1280, height: 720 };

const profile = { id: "p1", name: "Video", input: "screen", skip_backlog: false, source: "", regions: [] };

function mockApi(extra: Record<string, unknown> = {}) {
  vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
  const calls: { key: string; body: any }[] = [];
  let saved: object = profile;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => {
      const key = `${init?.method ?? "GET"} ${path.split("?")[0]}`;
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      calls.push({ key, body });
      if (key === "GET /api/profile") return new Response(JSON.stringify(saved));
      if (key === "PUT /api/profiles/p1") {
        saved = { id: "p1", ...body };
        return new Response(JSON.stringify(saved));
      }
      const routes: Record<string, unknown> = {
        "GET /api/sources": { sources: [monitor, video], engines: { windows: true, rapidocr: true } },
        "GET /api/watch": { watching: false, error: null },
        "POST /api/watch": { watching: true, error: null },
        "GET /api/components": { components: [{ id: "listen", title: "Nghe tiếng Anh", description: "", size_mb: 650, state: "missing", progress: 0, error: "" }] },
        ...extra,
      };
      const value = routes[key];
      if (value instanceof Response) return value.clone();
      return new Response(JSON.stringify(value ?? {}));
    }),
  );
  return calls;
}

afterEach(() => {
  resetPageState();
  capture.setProfileInput("screen", false);
  capture.set({ sources: [], sourceId: "", message: "" });
});

describe("a profile that reads sound", () => {
  it("starts with the window id, without a screen capture or a region", async () => {
    const calls = mockApi();
    const controller = new CaptureController();
    controller.setProfileInput("audio", false);
    controller.selectSavedSource("window:A video");
    await controller.runToggle(() => undefined);
    expect(calls.find((c) => c.key === "POST /api/watch")?.body).toEqual({ source_id: "window:7" });
    expect(calls.some((c) => c.key.includes("/api/capture"))).toBe(false);
    expect(controller.getState().message).toBe("");
  });

  it("asks for a window when none is chosen", async () => {
    const calls = mockApi();
    const controller = new CaptureController();
    controller.setProfileInput("audio", false);
    controller.selectSavedSource("monitor:1");
    await controller.runToggle(() => undefined);
    expect(calls.some((c) => c.key === "POST /api/watch")).toBe(false);
    expect(controller.getState().message).toContain("Chọn cửa sổ");
  });

  it("shows why the server cannot listen", async () => {
    mockApi({ "POST /api/watch": new Response(JSON.stringify({ detail: "Chưa cài thành phần." }), { status: 400 }) });
    const controller = new CaptureController();
    controller.setProfileInput("audio", false);
    controller.selectSavedSource("window:A video");
    await controller.runToggle(() => undefined);
    expect(controller.getState().message).toBe("Chưa cài thành phần.");
  });

  it("is chosen in the regions tab, which then offers windows only", async () => {
    const calls = mockApi();
    const user = userEvent.setup();
    setPageState("sub", "regions");
    render(<RegionEditor />);
    await capture.loadSources();
    await user.selectOptions(screen.getByLabelText("Đọc từ"), "audio");
    await waitFor(() => expect(pageState().input).toBe("audio"));
    expect(calls.find((c) => c.key === "PUT /api/profiles/p1")?.body.input).toBe("audio");
    const options = Array.from(screen.getByLabelText<HTMLSelectElement>("Nguồn").options).map((o) => o.value);
    expect(options).toEqual(["", "window:7"]);
    expect(screen.queryByText("Kéo trên ảnh để thêm vùng")).toBeNull();
    expect(screen.queryByRole("button", { name: "Làm mới ảnh" })).toBeNull();
    expect(await screen.findByRole("button", { name: "Tải về và cài" })).toBeTruthy();
    await user.click(screen.getByRole("switch", { name: "Bỏ câu cũ khi tụt quá xa" }));
    await waitFor(() => expect(calls.filter((c) => c.key === "PUT /api/profiles/p1").at(-1)?.body.skip_backlog).toBe(true));
    await user.click(screen.getByRole("switch", { name: "Chỉ hiện chữ tiếng Anh" }));
    await waitFor(() => expect(calls.filter((c) => c.key === "PUT /api/profiles/p1").at(-1)?.body.captions_only).toBe(true));
  });

  it("chooses how speech is recognized, and offers the component that choice needs", async () => {
    const part = (id: string, state: string) => ({ id, title: id, description: "", size_mb: 1, state, progress: 0, error: "" });
    const calls = mockApi({ "GET /api/components": { components: [part("listen", "ready"), part("listen-whisper", "missing")] } });
    const user = userEvent.setup();
    setPageState("sub", "regions");
    capture.setProfileInput("audio", false);
    render(<RegionEditor />);
    await capture.loadSources();
    const choice = screen.getByLabelText<HTMLSelectElement>("Cách nhận giọng nói");
    expect(choice.value).toBe("parakeet");
    expect(screen.queryByRole("button", { name: "Tải về và cài" })).toBeNull();
    await user.selectOptions(choice, "whisper-small");
    expect(await screen.findByRole("button", { name: "Tải về và cài" })).toBeTruthy();
    await waitFor(() => expect(calls.filter((c) => c.key === "PUT /api/profiles/p1").at(-1)?.body.recognizer).toBe("whisper-small"));
  });

  it("needs the listening component instead of a region", () => {
    const steps = buildSteps({ voiceReady: true, speechInstalled: true, translators: 1, regions: 0, input: "audio", listenInstalled: false });
    expect(steps.map((s) => [s.text, s.done, s.action])).toContainEqual(["Tải thành phần nhận giọng nói", false, "open-regions"]);
    expect(steps.some((s) => s.text === "Vẽ vùng chứa chữ")).toBe(false);
  });

  it("is called listening in the header", () => {
    const base = { connected: true, engineError: null, pending: 0, capture: null, input: "audio" as const };
    expect(pageStatus({ ...base, watch: { watching: true, error: null } }).text).toBe("Đang nghe");
    expect(pageStatus({ ...base, watch: { watching: false, error: "x" } }).text).toBe("Lỗi nghe");
  });
});
