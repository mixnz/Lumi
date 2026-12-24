import { useEffect, useState } from "react";

import { Card, Message, NumberField, SettingRow, Switch } from "../../components/ui";
import { useMessage } from "../../hooks/useMessage";
import { api, errorMessage } from "../../lib/api";
import { wholeNumber } from "../../lib/validate";

interface OverlayConfig {
  enabled: boolean;
  font_size: number;
  background: number;
  offset: number;
}

type Key = "font_size" | "background" | "offset";

const NUMBERS: { key: Key; label: string; name: string; description?: string; min: number; max: number; step: number }[] = [
  { key: "font_size", label: "Cỡ chữ", name: "Cỡ chữ", min: 14, max: 72, step: 2 },
  { key: "background", label: "Độ đậm nền (%)", name: "Độ đậm nền", min: 0, max: 100, step: 5 },
  { key: "offset", label: "Nâng lên (%)", name: "Độ nâng", description: "Số âm để hạ thấp xuống", min: -50, max: 50, step: 1 },
];

export function OverlayCard() {
  const [config, setConfig] = useState<OverlayConfig | null>(null);
  const [fields, setFields] = useState<Record<Key, string>>({ font_size: "", background: "", offset: "" });
  const [errors, setErrors] = useState<Partial<Record<Key, string>>>({});
  const [message, show] = useMessage();

  useEffect(() => {
    api<OverlayConfig>("/api/overlay").then((data) => {
      setConfig(data);
      setFields({ font_size: String(data.font_size), background: String(data.background), offset: String(data.offset) });
    }, () => undefined);
  }, []);

  const save = async (next: OverlayConfig) => {
    setConfig(next);
    try {
      await api("/api/overlay", { method: "PUT", body: next });
      show("Đã lưu.", "ok");
    } catch (error) {
      show(errorMessage(error, "Không lưu được."));
    }
  };

  const commit = (field: (typeof NUMBERS)[number]) => {
    if (!config) return;
    let value: number;
    try {
      value = wholeNumber(fields[field.key], field.name, field.min, field.max);
    } catch (error) {
      return setErrors((now) => ({ ...now, [field.key]: (error as Error).message }));
    }
    setErrors((now) => ({ ...now, [field.key]: "" }));
    if (value !== config[field.key]) void save({ ...config, [field.key]: value });
  };

  const label = "Phụ đề đè lên game";
  return (
    <Card id="overlay-settings">
      <SettingRow
        label={label}
        help="Hiện bản dịch tiếng Việt ngay phía trên ô quét (dưới ô nếu hết chỗ). Dùng được với game ở chế độ cửa sổ hoặc Borderless, không dùng được với Fullscreen độc quyền."
      >
        <Switch label={label} checked={!!config?.enabled} disabled={!config} onChange={(enabled) => config && void save({ ...config, enabled })} />
      </SettingRow>
      {config?.enabled &&
        NUMBERS.map((field) => (
          <SettingRow
            key={field.key}
            label={field.label}
            description={errors[field.key] ? <span className="field-error" role="alert">{errors[field.key]}</span> : field.description}
          >
            <NumberField
              label={field.label}
              min={field.min}
              max={field.max}
              step={field.step}
              value={fields[field.key]}
              onChange={(value) => setFields((now) => ({ ...now, [field.key]: value }))}
              onCommit={() => commit(field)}
            />
          </SettingRow>
        ))}
      <Message message={message} />
    </Card>
  );
}
