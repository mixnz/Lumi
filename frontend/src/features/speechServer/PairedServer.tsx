import { Badge, Button, SettingRow } from "../../components/ui";
import type { Kind } from "../../components/ui";
import type { ServerStatus, SpeechServerView } from "../../lib/types";

const STATE_TEXT = { loading: "Đang nạp giọng…", ready: "Sẵn sàng", failed: "Giọng lỗi" } as const;

export function serverBadge(status: ServerStatus | null): { text: string; kind: Kind } {
  if (!status) return { text: "Đang kiểm tra…", kind: "" };
  if (!status.reachable) return { text: "Không kết nối được", kind: "bad" };
  const state = status.state ?? "";
  const text = state ? STATE_TEXT[state] : "";
  return { text, kind: state === "ready" ? "ok" : state === "failed" ? "bad" : "" };
}

/** The server this PC is paired with: its name and address, how it is doing, check and unpair. */
export function PairedServer({
  view,
  status,
  help,
  onCheck,
  onUnpair,
}: {
  view: SpeechServerView;
  status: ServerStatus | null;
  help: string;
  onCheck: () => void;
  onUnpair: () => void;
}) {
  const badge = serverBadge(status);
  return (
    <SettingRow label={view.name} description={`${view.url}${view.active ? " · đang dùng" : ""}`} help={help}>
      <Badge kind={badge.kind}>{badge.text}</Badge>
      <Button onClick={onCheck}>Kiểm tra</Button>
      <Button variant="danger" onClick={onUnpair}>
        Bỏ ghép cặp
      </Button>
    </SettingRow>
  );
}
