import { useCallback, useEffect, useState } from "react";

import { Badge, Button, Field, Message, SettingRow, TextInput } from "../../components/ui";
import { useMessage } from "../../hooks/useMessage";
import { api, errorMessage } from "../../lib/api";
import type { FoundServer } from "../../lib/types";
import { FoundServers } from "../speechServer/FoundServers";

type View = { paired: boolean; name: string; url: string };
type Status = { reachable: boolean; state?: "loading" | "ready" | "failed"; model?: string; error?: string | null };

const STATE_TEXT = { loading: "Đang nạp model…", ready: "Sẵn sàng", failed: "Model lỗi" } as const;

function badge(status: Status | null): { text: string; kind: "" | "ok" | "bad" } {
  if (!status) return { text: "Đang kiểm tra…", kind: "" };
  if (!status.reachable || !status.state) return { text: "Không kết nối được", kind: "bad" };
  const text = `${STATE_TEXT[status.state]} · ${status.model}`;
  return { text, kind: status.state === "ready" ? "ok" : status.state === "failed" ? "bad" : "" };
}

/** The machine that recognizes speech: pair with it, see how it is doing, unpair. */
export function ListenServerCard() {
  const [view, setView] = useState<View | null>(null);
  const [status, setStatus] = useState<Status | null>(null);
  const [address, setAddress] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [found, setFound] = useState<FoundServer[]>([]);
  const [finding, setFinding] = useState(false);
  const [message, show] = useMessage();

  const check = useCallback(async () => {
    setStatus(null);
    const next = await api<Status>("/api/listen-server/status").catch(() => ({ reachable: false }));
    setStatus(next);
    if ("error" in next && next.error) show("Máy nhận giọng nói báo lỗi: " + next.error, "bad");
  }, [show]);

  const apply = useCallback(
    (next: View) => {
      setView(next);
      if (next.paired) void check();
    },
    [check],
  );

  useEffect(() => {
    api<View>("/api/listen-server").then(apply, () => undefined);
  }, [apply]);

  const find = async () => {
    setFinding(true);
    show("Đang tìm máy chủ trong mạng…");
    try {
      const list = await api<FoundServer[]>("/api/listen-server/discover");
      setFound(list);
      if (list.length) show("Chọn một máy rồi nhập mã 6 số hiện trên cửa sổ của nó.", "ok");
      else show("Không thấy máy chủ nào. Nhập địa chỉ bằng tay.");
    } catch (error) {
      show(errorMessage(error, "Không tìm được."), "bad");
    } finally {
      setFinding(false);
    }
  };

  const pair = async () => {
    if (!address.trim() || !code.trim()) return show("Nhập địa chỉ máy và mã 6 số.", "bad");
    setBusy(true);
    try {
      apply(await api<View>("/api/listen-server/pair", { method: "POST", body: { address: address.trim(), code: code.trim() } }));
      setCode("");
      show("Đã ghép cặp.", "ok");
    } catch (error) {
      show(errorMessage(error, "Không ghép cặp được."), "bad");
    } finally {
      setBusy(false);
    }
  };

  const unpair = async () => {
    try {
      apply(await api<View>("/api/listen-server", { method: "DELETE" }));
      show("Đã bỏ ghép cặp.", "ok");
    } catch (error) {
      show(errorMessage(error, "Không bỏ ghép cặp được."), "bad");
    }
  };

  if (!view) return null;
  const state = badge(status);
  return (
    <div className="card">
      {view.paired ? (
        <SettingRow label={view.name} description={view.url}>
          <Badge kind={state.kind}>{state.text}</Badge>
          <Button onClick={() => void check()}>Kiểm tra</Button>
          <Button variant="danger" onClick={() => void unpair()}>
            Bỏ ghép cặp
          </Button>
        </SettingRow>
      ) : (
        <>
          <div className="found-servers">
            <Button icon="refresh" onClick={() => void find()} disabled={finding}>
              Tìm máy chủ
            </Button>
            <FoundServers servers={found} detail="Model" onPick={(server) => setAddress(server.address)} />
          </div>
          <Field label="Địa chỉ máy nhận giọng nói">
            <TextInput label="Địa chỉ máy nhận giọng nói" placeholder="ví dụ 192.168.1.30:8766" value={address} onChange={(event) => setAddress(event.target.value)} />
          </Field>
          <Field label="Mã ghép cặp">
            <TextInput label="Mã ghép cặp" placeholder="mã 6 số" inputMode="numeric" maxLength={6} value={code} onChange={(event) => setCode(event.target.value)} />
          </Field>
          <p className="muted small">Địa chỉ và mã hiện trên cửa sổ của máy đó. “Tìm máy chủ” chỉ thấy máy cùng mạng nội bộ, qua VPN thì gõ địa chỉ.</p>
          <div className="dialog-actions">
            <Button variant="primary" onClick={() => void pair()} disabled={busy}>
              Ghép cặp
            </Button>
          </div>
        </>
      )}
      <Message message={message} />
    </div>
  );
}
