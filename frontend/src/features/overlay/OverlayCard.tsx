import { useEffect, useState } from "react";

import { Button, Card, Checkbox, Message, NumberField, Row } from "../../components/ui";
import { useMessage } from "../../hooks/useMessage";
import { api, errorMessage } from "../../lib/api";
import { wholeNumber } from "../../lib/validate";

interface OverlayConfig {
  enabled: boolean;
  font_size: number;
  background: number;
  offset: number;
}

interface Fields {
  font: string;
  background: string;
  offset: string;
}

export function OverlayCard() {
  const [enabled, setEnabled] = useState(false);
  const [fields, setFields] = useState<Fields>({ font: "", background: "", offset: "" });
  const [message, show] = useMessage();

  useEffect(() => {
    api<OverlayConfig>("/api/overlay").then((data) => {
      setEnabled(data.enabled);
      setFields({ font: String(data.font_size), background: String(data.background), offset: String(data.offset) });
    }, () => undefined);
  }, []);

  const save = async (nextEnabled: boolean) => {
    let body: OverlayConfig;
    try {
      body = {
        enabled: nextEnabled,
        font_size: wholeNumber(fields.font, "Cỡ chữ", 14, 72),
        background: wholeNumber(fields.background, "Độ đậm nền", 0, 100),
        offset: wholeNumber(fields.offset, "Độ nâng", -50, 50),
      };
    } catch (error) {
      show((error as Error).message);
      return;
    }
    try {
      await api("/api/overlay", { method: "PUT", body });
      show("Đã lưu.", "ok");
    } catch (error) {
      show(errorMessage(error, "Không lưu được."));
    }
  };

  const set = (key: keyof Fields) => (value: string) => setFields({ ...fields, [key]: value });

  return (
    <Card
      id="overlay-settings"
      title="Phụ đề đè lên màn hình"
      hint="Hiện bản dịch tiếng Việt ngay phía trên ô quét (nằm dưới ô nếu hết chỗ), câu mới đẩy câu cũ lên và câu cũ tự mờ dần. Dùng được với game ở chế độ cửa sổ hoặc Borderless, không dùng được với Fullscreen độc quyền."
    >
      <Row>
        <Checkbox
          label="Bật"
          checked={enabled}
          onChange={(next) => {
            setEnabled(next);
            void save(next);
          }}
        />
        <NumberField label="Cỡ chữ" min={14} max={72} step={2} value={fields.font} onChange={set("font")} />
        <NumberField label="Độ đậm nền (%)" min={0} max={100} step={5} value={fields.background} onChange={set("background")} />
        <NumberField
          label="Nâng lên (%)"
          title="Dương: nâng cao lên; âm: hạ thấp xuống (tính theo % chiều cao vùng chụp)"
          min={-50}
          max={50}
          step={1}
          value={fields.offset}
          onChange={set("offset")}
        />
        <Button onClick={() => void save(enabled)}>Lưu</Button>
        <Message message={message} />
      </Row>
    </Card>
  );
}
