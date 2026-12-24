import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { DeveloperCard } from "./DeveloperCard";

describe("DeveloperCard", () => {
  it("shows the saved state and saves at once when switched", async () => {
    const puts: unknown[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (_path: string, init?: RequestInit) => {
        if (init?.method === "PUT") puts.push(JSON.parse(String(init.body)));
        return new Response(JSON.stringify({ enabled: false }));
      }),
    );
    render(<DeveloperCard />);
    const toggle = await screen.findByRole("switch", { name: "Developer mode" });
    await waitFor(() => expect((toggle as HTMLInputElement).disabled).toBe(false));
    await userEvent.setup().click(toggle);
    await waitFor(() => expect(puts).toEqual([{ enabled: true }]));
  });
});
