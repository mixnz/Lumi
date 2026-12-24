import { useCallback, useEffect, useState } from "react";

import type { Kind } from "../../components/ui";
import { api, errorMessage } from "../../lib/api";
import { useServerState } from "../../lib/serverState";
import type { ServerState } from "../../lib/serverState";
import type { EngineEntry, EnginesView } from "../../lib/types";

type Show = (text: string, kind?: Kind) => void;
type Changed = EnginesView & { warning?: string | null };

/** Local models start and stop on their own time: their rows show the state the server last pushed. */
function withLocalStates(view: EnginesView | null, models: ServerState["local_models"] | undefined): EnginesView | null {
  if (!view || !models) return view;
  return {
    ...view,
    entries: view.entries.map((entry) => {
      const model = entry.kind === "local" ? models.find((m) => m.id === entry.model) : undefined;
      return model ? { ...entry, state: model.state, error: model.error } : entry;
    }),
  };
}

/** The translators list and everything done to it: switch on/off, edit, add, remove, test, start a local model. */
export function useEngines(show: Show) {
  const [loaded, setView] = useState<EnginesView | null>(null);
  const view = withLocalStates(loaded, useServerState((state) => state?.local_models));

  useEffect(() => {
    api<EnginesView>("/api/engines").then(setView, (error) => show(errorMessage(error, "Không đọc được danh sách engine.")));
  }, [show]);

  /** Runs a change; the server answers with the new list (and a warning when it cannot be used yet). */
  const change = useCallback(
    async (request: () => Promise<Changed>, done: string, failed: string): Promise<boolean> => {
      try {
        const data = await request();
        setView({ translators: data.translators, entries: data.entries });
        if (data.warning) show(`${done}, nhưng: ${data.warning}`);
        else show(done + ".", "ok");
        return true;
      } catch (error) {
        show(errorMessage(error, failed));
        return false;
      }
    },
    [show],
  );

  const id = (entry: EngineEntry) => encodeURIComponent(entry.id);

  const patch = (entry: EngineEntry, body: object, done: string) =>
    change(() => api<Changed>(`/api/engines/entries/${id(entry)}`, { method: "PUT", body }), done, "Không lưu được.");

  const remove = (entry: EngineEntry) =>
    window.confirm(`Xóa “${entry.label}” (kể cả khóa API đã lưu)?`)
      ? change(() => api<Changed>(`/api/engines/entries/${id(entry)}`, { method: "DELETE" }), "Đã xóa", "Không xóa được.")
      : Promise.resolve(false);

  const add = (body: object) =>
    change(() => api<Changed>("/api/engines/entries", { method: "POST", body }), "Đã thêm. Bật công tắc “Dịch” ở dòng đó để dùng", "Không thêm được.");

  const test = async (entry: EngineEntry) => {
    show(`Đang thử ${entry.label}…`);
    try {
      const result = await api<{ ok: boolean; text?: string; ms?: number; error?: string }>(`/api/engines/entries/${id(entry)}/test`, { method: "POST", body: {} });
      if (result.ok) show(`${entry.label}: “${result.text}” (${result.ms} ms)`, "ok");
      else show(`${entry.label}: ${result.error}`);
    } catch (error) {
      show(errorMessage(error, "Không thử được."));
    }
  };

  const toggleLocal = async (entry: EngineEntry) => {
    const running = entry.state === "running" || entry.state === "starting";
    const path = "/api/local-llm/" + encodeURIComponent(entry.model);
    try {
      await (running ? api(path, { method: "DELETE" }) : api(path, { method: "POST", body: {} }));
      setView(await api<EnginesView>("/api/engines"));
    } catch (error) {
      show(errorMessage(error, running ? "Không tắt được." : "Không bật được."));
    }
  };

  return { view, patch, remove, add, test, toggleLocal };
}
