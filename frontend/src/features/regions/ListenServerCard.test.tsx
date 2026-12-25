import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { ListenServerCard } from "./ListenServerCard";

const none = { paired: false, name: "", url: "" };
const box = { paired: true, name: "gpu-box", url: "http://gpu:8766" };

function mockApi() {
  const calls: { key: string; body: any }[] = [];
  let view = none;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init?: RequestInit) => {
      const key = `${init?.method ?? "GET"} ${path}`;
      calls.push({ key, body: init?.body ? JSON.parse(String(init.body)) : undefined });
      if (key === "POST /api/listen-server/pair") view = box;
      if (key === "DELETE /api/listen-server") view = none;
      if (key === "GET /api/listen-server/discover") return new Response(JSON.stringify([{ name: "Mini PC", address: "10.0.0.5:8766", profile: "small.en" }]));
      if (key === "GET /api/listen-server/status") return new Response(JSON.stringify({ reachable: true, state: "ready", model: "small.en" }));
      return new Response(JSON.stringify(view));
    }),
  );
  return calls;
}

it("pairs with the typed address and code, shows the model, and unpairs", async () => {
  const calls = mockApi();
  const user = userEvent.setup();
  render(<ListenServerCard />);
  await user.type(await screen.findByLabelText("Địa chỉ máy nhận giọng nói"), "gpu");
  await user.type(screen.getByLabelText("Mã ghép cặp"), "123456");
  await user.click(screen.getByRole("button", { name: "Ghép cặp" }));
  expect(calls.find((c) => c.key === "POST /api/listen-server/pair")?.body).toEqual({ address: "gpu", code: "123456" });
  expect(await screen.findByText("gpu-box")).toBeTruthy();
  expect(await screen.findByText("Sẵn sàng · small.en")).toBeTruthy();
  await user.click(screen.getByRole("button", { name: "Bỏ ghép cặp" }));
  await waitFor(() => expect(screen.getByLabelText("Địa chỉ máy nhận giọng nói")).toBeTruthy());
});

it("finds servers on the network and fills in the address of the one picked", async () => {
  const calls = mockApi();
  const user = userEvent.setup();
  render(<ListenServerCard />);
  await user.click(await screen.findByRole("button", { name: "Tìm máy chủ" }));
  await user.click(await screen.findByRole("button", { name: "Mini PC (10.0.0.5:8766)" }));
  expect((screen.getByLabelText("Địa chỉ máy nhận giọng nói") as HTMLInputElement).value).toBe("10.0.0.5:8766");
  await user.type(screen.getByLabelText("Mã ghép cặp"), "123456");
  await user.click(screen.getByRole("button", { name: "Ghép cặp" }));
  expect(calls.find((c) => c.key === "POST /api/listen-server/pair")?.body).toEqual({ address: "10.0.0.5:8766", code: "123456" });
});
