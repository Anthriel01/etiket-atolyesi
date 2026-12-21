import { useCallback, useEffect, useRef, useState } from "react";
import { errorText, http, url } from "@/lib/api";
import type { AudioRecord, Item, Status } from "./types";

const PAGE = 200;
type Page = { total: number; items: Item[] };

/** A window over the record list that grows in both directions. */
export function useRecords(sourceId: string, status: Status | "", q: string, anchor: number) {
  const [items, setItems] = useState<Item[] | null>(null);
  const [total, setTotal] = useState(0);
  const [start, setStart] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [turn, setTurn] = useState(0);
  const busy = useRef(false);
  const asked = useRef("");

  const fetchPage = useCallback(
    (offset: number) => http.get<Page>(url(`/audio/sources/${sourceId}/records`, { offset, limit: PAGE, status, q })),
    [sourceId, status, q],
  );

  useEffect(() => {
    const id = `${sourceId}|${status}|${q}|${turn}`;
    asked.current = id;
    const first = status || q ? 0 : Math.floor(anchor / PAGE) * PAGE;
    fetchPage(first).then(
      (p) => {
        if (asked.current !== id) return;
        setItems(p.items);
        setTotal(p.total);
        setStart(first);
        setError(null);
      },
      (e) => asked.current === id && setError(errorText(e)),
    );
    // anchor only decides where the first page starts
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fetchPage, turn]);

  const grow = useCallback(
    async (down: boolean) => {
      if (busy.current || !items) return;
      const offset = down ? start + items.length : Math.max(0, start - PAGE);
      if (down ? offset >= total : start === 0) return;
      busy.current = true;
      const id = asked.current;
      try {
        const p = await fetchPage(offset);
        if (asked.current !== id) return;
        const have = new Set(items.map((i) => i.key));
        const fresh = p.items.filter((i) => !have.has(i.key));
        setItems(down ? [...items, ...fresh] : [...fresh, ...items]);
        setTotal(p.total);
        if (!down) setStart(offset);
      } catch (e) {
        setError(errorText(e));
      } finally {
        busy.current = false;
      }
    },
    [items, start, total, fetchPage],
  );

  /** Updates a row in place; it stays visible under a filter until the list is reloaded. */
  const patch = useCallback((r: AudioRecord) => {
    setItems(
      (all) =>
        all?.map((i) =>
          i.key === r.key ? { ...i, preview: r.text.slice(0, 140), status: r.status, pending: r.pending } : i,
        ) ?? null,
    );
  }, []);

  return { items, total, start, error, grow, patch, reload: useCallback(() => setTurn((t) => t + 1), []) };
}
