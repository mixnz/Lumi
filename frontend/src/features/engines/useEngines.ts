import { useCallback, useEffect, useState } from "react";

import type { Kind } from "../../components/ui";
import { announce } from "../../lib/appEvents";
import { api, errorMessage } from "../../lib/api";
import type { EngineEntry, EnginesView } from "../../lib/types";

const LOCAL_POLL_MS = 2000;

type Show = (text: string, kind?: Kind) => void;
type Changed = EnginesView & { warning?: string | null };

interface LocalModel {
  id: string;
  state: EngineEntry["state"];
  error: string | null;
}

/** The translators list and everything done to it: switch on/off, edit, add, remove, test, start a local model. */
export function useEngines(show: Show) {
  const [view, setView] = useState<EnginesView | null>(null);

  useEffect(() => {
    api<EnginesView>("/api/engines").then(setView, (error) => show(errorMessage(error, "Không đọc được danh sách engine.")));
  }, [show]);

  // Local models start and stop on their own time: follow their state.
  useEffect(() => {
    const timer = setInterval(async () => {
      try {
        const { models } = await api<{ models: LocalModel[] }>("/api/local-llm");
        setView((current) =>
          current && {
            ...current,
            entries: current.entries.map((entry) => {
              const model = entry.kind === "local" ? models.find((m) => m.id === entry.model) : undefined;
              return model ? { ...entry, state: model.state, error: model.error } : entry;
            }),
          },
        );
      } catch {
        // the next tick tries again
      }
    }, LOCAL_POLL_MS);
    return () => clearInterval(timer);
  }, []);

  /** Runs a change; the server answers with the new list (and a warning when it cannot be used yet). */
  const change = useCallback(
    async (request: () => Promise<Changed>, done: string, failed: string): Promise<boolean> => {
      try {
        const data = await request();
        setView({ translators: data.translators, entries: data.entries });
        announce("engines-changed");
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
    change(() => api<Changed>("/api/engines/entries", { method: "POST", body }), "Đã thêm. Tick “Dịch” ở dòng đó để dùng", "Không thêm được.");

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
      announce("engines-changed");
    } catch (error) {
      show(errorMessage(error, "Không bật được."));
    }
  };

  return { view, patch, remove, add, test, toggleLocal };
}
