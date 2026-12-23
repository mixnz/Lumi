import { useEffect, useState } from "react";

import { Card, HotkeyInput, Message, NumberField, Row } from "../../components/ui";
import { useMessage } from "../../hooks/useMessage";
import { api, errorMessage } from "../../lib/api";
import { wholeNumber } from "../../lib/validate";

interface Hotkeys {
  cycle: string;
  scan: string;
  seconds: number;
  errors?: Record<string, string>;
}

const FIELD_NAMES: Record<string, string> = { cycle: "Phím chuyển vùng", scan: "Phím đọc vùng" };

export function HotkeysCard() {
  const [keys, setKeys] = useState({ cycle: "", scan: "" });
  const [seconds, setSeconds] = useState("");
  const [message, show] = useMessage();

  const apply = (data: Hotkeys): boolean => {
    setKeys({ cycle: data.cycle, scan: data.scan });
    setSeconds(String(data.seconds));
    const problems = Object.entries(data.errors ?? {}).filter(([, text]) => text);
    if (problems.length) show(problems.map(([key, text]) => `${FIELD_NAMES[key] ?? key}: ${text}`).join(" "));
    return problems.length === 0;
  };

  useEffect(() => {
    api<Hotkeys>("/api/hotkeys").then(apply, () => undefined);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const save = async (changes: Partial<typeof keys>) => {
    let secondsValue: number;
    try {
      secondsValue = wholeNumber(seconds, "Thời gian đọc", 2, 15);
    } catch (error) {
      show((error as Error).message);
      return;
    }
    try {
      const data = await api<Hotkeys>("/api/hotkeys", { method: "PUT", body: { ...keys, seconds: secondsValue, ...changes } });
      if (apply(data)) show("Đã lưu.", "ok");
    } catch (error) {
      show(errorMessage(error, "Không lưu được."));
    }
  };

  return (
    <Card
      id="hotkey-settings"
      title="Phím tắt cho vùng “Bấm phím”"
      hint="Vùng có chế độ “Bấm phím” không được quét liên tục. Phím thứ nhất chuyển qua lại giữa các vùng đó (một khung hiện lên màn hình), phím thứ hai đọc vùng đang chọn trong vài giây. Hoạt động khi game đang mở, sau khi bấm “Bắt đầu”. Bấm vào ô rồi nhấn tổ hợp phím để gán; Backspace để tắt phím đó."
    >
      <Row>
        <HotkeyInput label="Chuyển vùng" value={keys.cycle} onChange={(cycle) => void save({ cycle })} />
        <HotkeyInput label="Đọc vùng" value={keys.scan} onChange={(scan) => void save({ scan })} />
        <NumberField label="Đọc trong (giây)" min={2} max={15} step={1} value={seconds} onChange={setSeconds} onCommit={() => void save({})} />
        <Message message={message} />
      </Row>
    </Card>
  );
}
