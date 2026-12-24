import { act, render, screen, waitFor } from "@testing-library/react";

import { resetPageState } from "../../lib/pageState";
import { receiveServerState, resetServerState } from "../../lib/serverState";
import { stateWith } from "../../lib/testState";
import { StartBanner } from "./StartBanner";

vi.mock("../../lib/events", () => ({ eventStream: () => ({ on: () => () => undefined, onReconnect: () => () => undefined }) }));

afterEach(() => {
  resetPageState();
  resetServerState();
});

describe("StartBanner", () => {
  it("reads again only when the server says something changed", async () => {
    let regions: object[] = [];
    let enabled = false;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (path: string) => {
        const routes: Record<string, unknown> = {
          "/api/status": { engine: { state: "none", profile: null, error: null }, profiles: [] },
          "/api/profile": { regions },
          "/api/engines": { translators: [], entries: [{ enabled }] },
        };
        return new Response(JSON.stringify(routes[path] ?? {}));
      }),
    );
    receiveServerState(stateWith({ components: [{ id: "speech-cpu", state: "missing" }] }));
    render(<StartBanner />);
    expect(await screen.findByText(/Tải thành phần giọng đọc/)).toBeTruthy();
    expect(screen.getByText(/Chọn nguồn/).closest("li")?.className).toBe("todo");

    regions = [{}];
    enabled = true;
    act(() => receiveServerState(stateWith({ revision: "boot-1" })));
    await waitFor(() => expect(screen.getByText(/Chọn nguồn/).closest("li")?.className).toBe("done"));
    await waitFor(() => expect(screen.getByText(/Tick “Dịch”/).closest("li")?.className).toBe("done"));
    expect(screen.getByText(/Nạp giọng đọc/)).toBeTruthy();
  });
});
