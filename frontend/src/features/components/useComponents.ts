import { useCallback, useEffect, useRef, useState } from "react";

import type { Kind } from "../../components/ui";
import { announce } from "../../lib/appEvents";
import { api, errorMessage } from "../../lib/api";
import type { ComponentItem } from "../../lib/types";

const POLL_MS = 1000;

/** The optional downloads: the list, refreshed every second while one installs, and install / remove. */
export function useComponents(show: (text: string, kind?: Kind) => void) {
  const [items, setItems] = useState<ComponentItem[] | null>(null);
  const wasInstalling = useRef(false);

  const load = useCallback(async () => {
    try {
      const data = await api<{ components: ComponentItem[] }>("/api/components");
      setItems(data.components);
      const installing = data.components.some((item) => item.state === "installing");
      if (wasInstalling.current && !installing) {
        announce("components-changed"); // the OCR engine list may have changed
        const failed = data.components.find((item) => item.state === "failed");
        if (failed) show(`${failed.title}: ${failed.error}`);
        else show("Đã cài xong.", "ok");
      }
      wasInstalling.current = installing;
    } catch (error) {
      show(errorMessage(error, "Không đọc được danh sách thành phần."));
    }
  }, [show]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!items?.some((item) => item.state === "installing")) return;
    const timer = setTimeout(() => void load(), POLL_MS);
    return () => clearTimeout(timer);
  }, [items, load]);

  const install = async (item: ComponentItem) => {
    try {
      await api(`/api/components/${item.id}/install`, { method: "POST", body: {} });
      show(`Đang tải ${item.title}…`);
      await load();
    } catch (error) {
      show(errorMessage(error, "Không bắt đầu được."));
    }
  };

  const remove = async (item: ComponentItem) => {
    if (!window.confirm(`Gỡ “${item.title}”? Gói đã nạp chỉ biến mất sau khi khởi động lại Lumi.`)) return;
    try {
      await api(`/api/components/${item.id}`, { method: "DELETE" });
      await load();
      announce("components-changed");
    } catch (error) {
      show(errorMessage(error, "Không gỡ được."));
    }
  };

  return { items, install, remove };
}
