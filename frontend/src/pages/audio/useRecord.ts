import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { ApiError, errorText, http, url } from "@/lib/api";
import type { AudioRecord, Status } from "./types";

export type SaveState = "clean" | "dirty" | "saving" | "failed";
const PAUSE = 1500;

/** One open record: its draft text and an ordered queue of saves. */
export function useRecord(sourceId: string, key: string | null, onSaved: (r: AudioRecord) => void) {
  const [record, setRecord] = useState<AudioRecord | null>(null);
  const [draft, setDraft] = useState("");
  const [state, setState] = useState<SaveState>("clean");
  const [error, setError] = useState<string | null>(null);
  const live = useRef({ key: null as string | null, draft: "", base: "" });
  const queue = useRef<Promise<unknown>>(Promise.resolve());
  const saved = useRef(onSaved);
  saved.current = onSaved;

  const show = useCallback((r: AudioRecord) => {
    live.current = { key: r.key, draft: r.text, base: r.text };
    setRecord(r);
    setDraft(r.text);
    setState("clean");
    setError(null);
  }, []);

  const save = useCallback(
    (status?: Status): Promise<boolean> => {
      const job = async () => {
        const { key: k, draft: text, base } = live.current;
        if (k === null || (text === base && !status)) return true;
        setState("saving");
        try {
          const body = { status, ...(text !== base && { text, expected: base }) };
          const r = await http.put<AudioRecord>(url(`/audio/sources/${sourceId}/record`, { key: k }), body);
          saved.current(r);
          if (live.current.key === k) {
            live.current.base = r.text;
            setRecord(r);
            setState(live.current.draft === r.text ? "clean" : "dirty");
          }
          return true;
        } catch (e) {
          if (live.current.key === k) setState("failed");
          const busy = e instanceof ApiError && e.status === 423;
          toast.error(errorText(e), {
            id: "save",
            description: busy ? "Düzeltmen kaybolmadı, dosya boşalınca yeniden denenir." : undefined,
          });
          return false;
        }
      };
      const run = queue.current.then(job);
      queue.current = run;
      return run;
    },
    [sourceId],
  );

  useEffect(() => {
    if (key === null) return;
    const ctl = new AbortController();
    queue.current
      .then(() => http.get<AudioRecord>(url(`/audio/sources/${sourceId}/record`, { key }), ctl.signal))
      .then(show, (e) => !ctl.signal.aborted && setError(errorText(e)));
    return () => ctl.abort();
  }, [sourceId, key, show]);

  useEffect(() => {
    if (state !== "dirty") return;
    const timer = setTimeout(() => save(), PAUSE);
    return () => clearTimeout(timer);
  }, [draft, state, save]);

  useEffect(() => {
    const warn = (e: BeforeUnloadEvent) => {
      if (live.current.draft === live.current.base) return;
      save();
      e.preventDefault();
    };
    window.addEventListener("beforeunload", warn);
    return () => {
      window.removeEventListener("beforeunload", warn);
      save();
    };
  }, [save]);

  const edit = useCallback((text: string) => {
    live.current.draft = text;
    setDraft(text);
    setState(text === live.current.base ? "clean" : "dirty");
  }, []);

  /** Re-reads the open record after its file changed, unless the user is already typing again. */
  const refresh = useCallback(async () => {
    const k = live.current.key;
    if (k === null) return;
    const r = await http.get<AudioRecord>(url(`/audio/sources/${sourceId}/record`, { key: k }));
    if (live.current.key === k && live.current.draft === live.current.base) show(r);
  }, [sourceId, show]);

  const revert = useCallback(async () => {
    const k = live.current.key;
    if (k === null) return;
    await queue.current;
    try {
      const r = await http.post<AudioRecord>(url(`/audio/sources/${sourceId}/revert`, { key: k }));
      show(r);
      saved.current(r);
    } catch (e) {
      toast.error(errorText(e));
    }
  }, [sourceId, show]);

  return { record, draft, state, error, edit, save, revert, refresh };
}
