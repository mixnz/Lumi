import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { SpeechServerCard } from "./SpeechServerCard";

function mockApi(routes: Record<string, unknown>) {
  const fetchMock = vi.fn(async (path: string, init?: RequestInit) => {
    const key = `${init?.method ?? "GET"} ${path}`;
    if (!(key in routes)) throw new Error("unexpected " + key);
    return new Response(JSON.stringify(routes[key]), { status: 200, headers: { "Content-Type": "application/json" } });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

const UNPAIRED = { paired: false, name: null, url: null, active: false };
const PAIRED = { paired: true, name: "Mini PC", url: "http://10.0.0.5:8765", active: false };

describe("SpeechServerCard", () => {
  it("shows the pairing form when nothing is paired", async () => {
    mockApi({ "GET /api/speech-server": UNPAIRED });
    render(<SpeechServerCard />);
    await userEvent.setup().click(await screen.findByRole("button", { name: "Ghép cặp…" }));
    expect(screen.getByRole("dialog")).toBeTruthy();
  });

  it("fills the address from a found server and pairs", async () => {
    const fetchMock = mockApi({
      "GET /api/speech-server": UNPAIRED,
      "GET /api/speech-server/discover": [{ name: "Mini PC", address: "10.0.0.5:8765", profile: "cpu-light" }],
      "POST /api/speech-server/pair": PAIRED,
      "GET /api/speech-server/status": { reachable: true, state: "ready" },
    });
    const user = userEvent.setup();
    render(<SpeechServerCard />);
    await user.click(await screen.findByRole("button", { name: "Ghép cặp…" }));
    await user.click(screen.getByRole("button", { name: "Tìm máy chủ" }));
    await user.click(await screen.findByRole("button", { name: /Mini PC/ }));
    expect((screen.getByLabelText("Địa chỉ máy chủ") as HTMLInputElement).value).toBe("10.0.0.5:8765");
    await user.type(screen.getByLabelText("Mã ghép cặp"), "123456");
    await user.click(screen.getByRole("button", { name: "Ghép cặp" }));
    expect(await screen.findByText("Sẵn sàng")).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
    const pairCall = fetchMock.mock.calls.find(([, init]) => init?.method === "POST");
    expect(JSON.parse(String(pairCall?.[1]?.body))).toEqual({ address: "10.0.0.5:8765", code: "123456" });
  });

  it("asks for both fields before pairing", async () => {
    mockApi({ "GET /api/speech-server": UNPAIRED });
    const user = userEvent.setup();
    render(<SpeechServerCard />);
    await user.click(await screen.findByRole("button", { name: "Ghép cặp…" }));
    await user.click(screen.getByRole("button", { name: "Ghép cặp" }));
    expect(screen.getByRole("status").textContent).toContain("Nhập địa chỉ");
  });

  it("unpairs and goes back to the form", async () => {
    mockApi({
      "GET /api/speech-server": PAIRED,
      "GET /api/speech-server/status": { reachable: false },
      "DELETE /api/speech-server": UNPAIRED,
    });
    const user = userEvent.setup();
    render(<SpeechServerCard />);
    expect(await screen.findByText("Không kết nối được")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Bỏ ghép cặp" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Ghép cặp…" })).toBeTruthy());
  });
});
