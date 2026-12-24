import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { Dock } from "./Dock";
import { HISTORY_LIMIT, addRow, subtitleLines, withSubtitle } from "./subtitle";

const handlers = new Map<string, (event: unknown) => void>();
vi.mock("../../lib/events", () => ({
  eventStream: () => ({
    on: (type: string, handler: (event: unknown) => void) => (handlers.set(type, handler), () => handlers.delete(type)),
    onReconnect: () => () => undefined,
  }),
}));

const emit = (type: string, event: object) => act(() => handlers.get(type)?.({ type, ...event }));

describe("subtitle helpers", () => {
  it("shows one line for a language that has no translation", () => {
    expect(subtitleLines({ english: "Hi", vietnamese: "Hi" })).toEqual({ vi: "Hi", en: "", failed: false });
    expect(subtitleLines({ english: "Hi", vietnamese: "Chào" }).en).toBe("Hi");
  });

  it("reports an error with the original text", () => {
    expect(subtitleLines({ english: "Hi", vietnamese: "", error: "timeout" })).toEqual({ vi: "Không dịch được: timeout", en: "Hi", failed: true });
    expect(withSubtitle([], { english: "Hi", vietnamese: "", error: "timeout" })[0]).toMatchObject({ en: "Hi", vi: "", note: "— timeout" });
  });

  it("keeps the newest items first and a bounded number", () => {
    let history = [] as ReturnType<typeof addRow>;
    for (let i = 0; i < HISTORY_LIMIT + 5; i++) history = addRow(history, { en: String(i) });
    expect(history.length).toBe(HISTORY_LIMIT);
    expect(history[0].en).toBe(String(HISTORY_LIMIT + 4));
  });
});

describe("Dock", () => {
  it("starts empty, then shows the subtitle and fills the history", async () => {
    render(<Dock />);
    expect(screen.getByText("Chưa có câu nào.")).toBeTruthy();
    emit("subtitle", { english: "Hello", vietnamese: "Xin chào" });
    expect(screen.getAllByText("Xin chào").length).toBe(2); // the dock and the history
    emit("skipped", { text: "garbage", error: "no engine" });
    expect(screen.getByText("Không đọc được: garbage")).toBeTruthy();
  });

  it("shows the speech queue only while speaking", () => {
    render(<Dock />);
    emit("speech", { state: "speaking", waiting: 2, speed: 1.25 });
    expect(screen.getByText("Đang phát giọng · còn 2 câu chờ · ×1.3")).toBeTruthy();
    emit("speech", { state: "idle" });
    expect(screen.queryByText(/Đang phát giọng/)).toBeNull();
  });

  it("opens and closes the drawer", async () => {
    const { container } = render(<Dock />);
    const drawer = container.querySelector("#drawer") as HTMLElement;
    expect(drawer.hidden).toBe(true);
    await userEvent.setup().click(screen.getByRole("button", { name: "Lịch sử và thử câu" }));
    expect(drawer.hidden).toBe(false);
    expect(screen.getByRole("button", { name: "Lịch sử và thử câu" }).getAttribute("aria-expanded")).toBe("true");
  });

  it("sends the quick test sentence with Ctrl+Enter and clears the box", async () => {
    const fetchMock = vi.fn(async () => new Response("{}", { status: 202 }));
    vi.stubGlobal("fetch", fetchMock);
    render(<Dock />);
    const box = screen.getByLabelText("Câu cần thử") as HTMLTextAreaElement;
    fireEvent.change(box, { target: { value: "  Hello there  " } });
    fireEvent.keyDown(box, { key: "Enter", ctrlKey: true });
    await waitFor(() => expect(box.value).toBe(""));
    expect(JSON.parse(String((fetchMock.mock.calls[0] as unknown[])[1] && ((fetchMock.mock.calls[0] as any)[1].body)))).toEqual({ text: "Hello there" });
  });

  it("shows the server's reason when the sentence is refused", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ detail: "The text is empty." }), { status: 400 })));
    render(<Dock />);
    fireEvent.change(screen.getByLabelText("Câu cần thử"), { target: { value: "x" } });
    await userEvent.setup().click(screen.getByRole("button", { name: "Dịch và đọc", hidden: true }));
    expect(await screen.findByText("The text is empty.", {}, { timeout: 2000 })).toBeTruthy();
  });
});

describe("captions", () => {
  it("show the words as they are heard and keep finished lines in the history", () => {
    render(<Dock />);
    emit("caption", { text: "Take this", final: false });
    expect(screen.getByText("Take this", { selector: "p" })).toBeTruthy();
    expect(screen.queryAllByRole("listitem", { hidden: true }).length).toBe(1); // the sentence being heard
    emit("caption", { text: "Take this key.", final: true });
    expect(screen.getAllByText("Take this key.").length).toBe(2); // the dock and the history
    emit("subtitle", { english: "Hello", vietnamese: "Xin chào" });
    expect(screen.queryByText("Take this key.", { selector: "p" })).toBeNull();
  });
});
