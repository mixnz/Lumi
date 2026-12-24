import { act, render, screen } from "@testing-library/react";

import { Dock } from "./Dock";

const handlers = new Map<string, (event: unknown) => void>();
vi.mock("../../lib/events", () => ({
  eventStream: () => ({
    on: (type: string, handler: (event: unknown) => void) => (handlers.set(type, handler), () => handlers.delete(type)),
    onReconnect: () => () => undefined,
  }),
}));

const emit = (type: string, event: object) => act(() => handlers.get(type)?.({ type, ...event }));
const rows = () => screen.queryAllByRole("listitem", { hidden: true }).map((row) => row.textContent);

describe("history", () => {
  it("shows the English, then the Vietnamese, then that the audio is ready, in one row per sentence", () => {
    render(<Dock />);
    emit("hearing", { text: "Take this" });
    expect(rows()).toEqual(["Take this"]);
    emit("hearing", { text: "" });
    emit("line", { line: 1, english: "Take this key." });
    expect(rows()).toEqual(["Take this key."]);
    emit("line", { line: 2, english: "Go now." });
    emit("subtitle", { line: 1, english: "Take this key.", vietnamese: "Cầm lấy chìa khoá." });
    expect(rows()).toEqual(["Go now.", "Take this key.Cầm lấy chìa khoá."]);
    expect(screen.queryByLabelText("Đã có âm thanh")).toBeNull();
    emit("audio", { line: 1 });
    expect(rows()).toEqual(["Go now.", "Take this key.🔊 Cầm lấy chìa khoá."]);
    emit("skipped", { line: 2, text: "Đi ngay.", error: "no engine" });
    expect(rows()).toEqual(["Go now.no engine", "Take this key.🔊 Cầm lấy chìa khoá."]);
  });
});
