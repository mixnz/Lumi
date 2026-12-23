import { useEffect, useState } from "react";

import { Badge, Button, Card, Message, Row, Select } from "../../components/ui";
import type { Kind } from "../../components/ui";
import { useMessage } from "../../hooks/useMessage";
import { api, errorMessage } from "../../lib/api";
import type { EngineStatus } from "../../lib/types";
import { useEngine } from "./useEngine";

export const PROFILE_LABELS: Record<string, string> = {
  "cpu-light": "CPU nhẹ (khuyên dùng)",
  cpu: "CPU chất lượng cao",
  gpu: "GPU (NVIDIA)",
  remote: "Máy chủ giọng nói (máy khác)",
};

const STATE_TEXT: Record<EngineStatus["state"], string> = {
  none: "Chưa nạp giọng",
  loading: "Đang nạp giọng…",
  ready: "Giọng sẵn sàng",
  failed: "Nạp giọng lỗi",
};

export function engineBadge(status: EngineStatus): { text: string; kind: Kind } {
  const kind: Kind = status.state === "ready" ? "ok" : status.state === "failed" ? "bad" : "";
  const label = status.profile && status.state !== "none" ? ` (${PROFILE_LABELS[status.profile] ?? status.profile})` : "";
  return { text: STATE_TEXT[status.state] + label, kind };
}

export function VoiceCard() {
  const { profiles, status } = useEngine();
  const options = [...profiles, "remote"].map((value) => ({ value, label: PROFILE_LABELS[value] ?? value }));
  const [choice, setChoice] = useState("");
  const [message, show] = useMessage();

  // The selection follows the engine that is loaded; before one is, it starts on the one that runs everywhere.
  useEffect(() => {
    if (status.profile && options.some((option) => option.value === status.profile)) setChoice(status.profile);
    else if (!choice && profiles.length) setChoice(profiles.includes("cpu-light") ? "cpu-light" : profiles[0]);
  }, [status.profile, profiles.join(",")]); // eslint-disable-line react-hooks/exhaustive-deps

  const load = async () => {
    show("");
    try {
      await api("/api/engine", { body: { profile: choice } });
    } catch (error) {
      show(errorMessage(error, "Nạp giọng lỗi."));
    }
  };

  const badge = engineBadge(status);
  return (
    <Card
      id="voice"
      title="Giọng đọc"
      hint="Nạp giọng một lần mỗi lần mở app. “CPU nhẹ” chạy ở mọi máy; “GPU” cần card NVIDIA và PyTorch."
    >
      <Row>
        <Select aria-label="Giọng đọc" options={options} value={choice} onChange={(event) => setChoice(event.target.value)} />
        <Button primary onClick={load} disabled={status.state === "loading" || !choice}>
          Nạp giọng
        </Button>
        <Badge kind={badge.kind}>{badge.text}</Badge>
      </Row>
      <Message message={status.error ? { text: "Lỗi giọng đọc: " + status.error, kind: "", version: 0 } : message} />
    </Card>
  );
}
