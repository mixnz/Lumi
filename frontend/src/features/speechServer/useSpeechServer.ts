import { useCallback, useEffect, useState } from "react";

import type { Kind } from "../../components/ui";
import { api, errorMessage } from "../../lib/api";
import type { FoundServer, ServerStatus, SpeechServerView } from "../../lib/types";

type Show = (text: string, kind?: Kind) => void;

/** Everything the speech-server settings do against the API: pairing, searching, checking the paired one. */
export function useSpeechServer(show: Show) {
  const [view, setView] = useState<SpeechServerView | null>(null);
  const [status, setStatus] = useState<ServerStatus | null>(null);
  const [found, setFound] = useState<FoundServer[]>([]);
  const [busy, setBusy] = useState<"find" | "pair" | null>(null);

  const check = useCallback(async () => {
    setStatus(null);
    const next = await api<ServerStatus>("/api/speech-server/status").catch(() => ({ reachable: false }) as ServerStatus);
    setStatus(next);
    if (next.error) show("Máy chủ báo lỗi: " + next.error);
  }, [show]);

  const apply = useCallback(
    (next: SpeechServerView) => {
      setView(next);
      if (next.paired) void check();
    },
    [check],
  );

  useEffect(() => {
    api<SpeechServerView>("/api/speech-server").then(apply, () => undefined);
  }, [apply]);

  const find = async () => {
    setBusy("find");
    show("Đang tìm máy chủ trong mạng…");
    try {
      const list = await api<FoundServer[]>("/api/speech-server/discover");
      setFound(list);
      if (list.length) show("Chọn một máy rồi nhập mã 6 số hiện trên cửa sổ của nó.", "ok");
      else show("Không thấy máy chủ nào. Nhập địa chỉ bằng tay.");
    } catch (error) {
      show(errorMessage(error, "Không tìm được."), "bad");
    } finally {
      setBusy(null);
    }
  };

  const pair = async (address: string, code: string): Promise<boolean> => {
    if (!address.trim() || !code.trim()) {
      show("Nhập địa chỉ máy chủ và mã 6 số.", "bad");
      return false;
    }
    setBusy("pair");
    show("Đang ghép cặp…");
    try {
      apply(await api<SpeechServerView>("/api/speech-server/pair", { method: "POST", body: { address: address.trim(), code: code.trim() } }));
      show("Đã ghép cặp. Chọn “Máy chủ giọng nói” ở danh sách giọng rồi bấm “Nạp giọng”.", "ok");
      return true;
    } catch (error) {
      show(errorMessage(error, "Không ghép cặp được."), "bad");
      return false;
    } finally {
      setBusy(null);
    }
  };

  const unpair = async () => {
    try {
      apply(await api<SpeechServerView>("/api/speech-server", { method: "DELETE" }));
      show("Đã bỏ ghép cặp.", "ok");
    } catch (error) {
      show(errorMessage(error, "Không bỏ ghép cặp được."), "bad");
    }
  };

  return { view, status, found, busy, check, find, pair, unpair };
}
