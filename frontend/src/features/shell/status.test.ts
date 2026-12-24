import { pageStatus } from "./status";
import type { StatusInput } from "./status";

const ready: StatusInput = { connected: true, watch: { watching: false, error: null }, engineError: null, pending: 0, capture: null };

describe("pageStatus", () => {
  it("says one thing, the most urgent first", () => {
    const everything: StatusInput = {
      connected: false,
      watch: { watching: true, error: "boom" },
      engineError: "no voice",
      pending: 2,
      capture: { running: true, frame: null },
    };
    expect(pageStatus(everything)).toEqual({ text: "Mất kết nối", tone: "bad" });
    expect(pageStatus({ ...everything, connected: true })).toEqual({ text: "Lỗi OCR", tone: "bad", detail: "boom" });
    const noOcrError = { ...everything, connected: true, watch: { watching: true, error: null } };
    expect(pageStatus(noOcrError)).toEqual({ text: "Lỗi giọng đọc", tone: "bad", detail: "no voice" });
    // reading comes before the setup steps still to do
    expect(pageStatus({ ...noOcrError, engineError: null }).text).toBe("Đang chờ khung hình…");
    const reading = { ...noOcrError, engineError: null, capture: null };
    expect(pageStatus(reading)).toEqual({ text: "Đang đọc màn hình", tone: "live" });
    expect(pageStatus({ ...reading, watch: { watching: false, error: null } })).toEqual({ text: "Còn 2 việc cần làm", tone: "warn" });
  });

  it("tells reading from ready", () => {
    expect(pageStatus(ready)).toEqual({ text: "Sẵn sàng", tone: "ok" });
    expect(pageStatus({ ...ready, watch: { watching: true, error: null }, capture: { running: true, frame: { width: 800, height: 600 } } })).toEqual({
      text: "Đang đọc màn hình",
      tone: "live",
      detail: "Đang chụp 800×600",
    });
  });

  it("does not guess before it knows", () => {
    expect(pageStatus({ ...ready, connected: null }).text).toBe("Đang kết nối…");
    expect(pageStatus({ ...ready, pending: null }).text).toBe("Đang kết nối…");
  });
});
