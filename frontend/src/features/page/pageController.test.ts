import { pageState, resetPageState } from "../../lib/pageState";
import { receiveServerState, resetServerState } from "../../lib/serverState";
import { stateWith } from "../../lib/testState";
import { capture } from "../regions/captureController";
import { openProfile, startPageController } from "./pageController";

vi.mock("../../lib/events", () => ({ eventStream: () => ({ on: () => () => undefined }) }));

function mockApi() {
  const calls: string[] = [];
  const routes: Record<string, unknown> = {
    "/api/profiles": { active: "a" },
    "/api/profile": { id: "a", source: "" },
    "/api/regions": [],
    "/api/sources": { sources: [], engines: { windows: true, rapidocr: true } },
    "/api/capture": { running: false, frame: null },
    "/api/watch": { watching: false },
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => {
      calls.push(`${init?.method ?? "GET"} ${path}`);
      return new Response(JSON.stringify(routes[path] ?? {}));
    }),
  );
  return calls;
}

let stop: () => void = () => undefined;

async function start() {
  const calls = mockApi();
  stop = startPageController();
  await vi.waitFor(() => expect(pageState().profileVersion).toBe(1));
  await vi.waitFor(() => expect(calls).toContain("GET /api/capture"));
  await new Promise((resolve) => setTimeout(resolve, 0));
  calls.length = 0;
  return calls;
}

beforeEach(() => capture.set({ capturing: false, sourceId: "", sources: [] }));
afterEach(() => {
  stop();
  vi.useRealTimers();
  resetPageState();
  resetServerState();
});

describe("page controller", () => {
  it("asks the server nothing while nothing happens", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const calls = await start();
    capture.set({ capturing: true });
    await vi.advanceTimersByTimeAsync(10_000);
    expect(calls).toEqual([]);
  });

  it("notices a capture that ended by itself from the server's state", async () => {
    await start();
    capture.set({ capturing: true });
    receiveServerState(stateWith());
    await vi.waitFor(() => expect(capture.getState().capturing).toBe(false));
    expect(pageState().capture).toEqual({ running: false, frame: null });
  });

  it("reads the sources again when a component changed, not on the first state", async () => {
    const calls = await start();
    receiveServerState(stateWith({ components: [{ id: "ocr", state: "installing" }] }));
    receiveServerState(stateWith({ components: [{ id: "ocr", state: "installing" }], revision: "boot-1" }));
    expect(calls).not.toContain("GET /api/sources");
    receiveServerState(stateWith({ components: [{ id: "ocr", state: "ready" }] }));
    await vi.waitFor(() => expect(calls).toContain("GET /api/sources"));
  });

  it("switches only to another profile than the active one", async () => {
    const calls = await start();
    openProfile({ id: "a" });
    expect(calls).toEqual([]);
    openProfile({ id: "b" });
    await vi.waitFor(() => expect(calls).toContain("POST /api/profiles/b/activate"));
  });
});
