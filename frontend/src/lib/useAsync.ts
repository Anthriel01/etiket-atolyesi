import { useCallback, useEffect, useState } from "react";
import { errorText } from "./api";

/** Loads on mount and whenever `load` changes; `reload` keeps the old data on screen. */
export function useAsync<T>(load: (signal: AbortSignal) => Promise<T>) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [turn, setTurn] = useState(0);
  useEffect(() => {
    const ctl = new AbortController();
    load(ctl.signal).then(
      (d) => {
        if (ctl.signal.aborted) return;
        setData(d);
        setError(null);
      },
      (e) => !ctl.signal.aborted && setError(errorText(e)),
    );
    return () => ctl.abort();
  }, [load, turn]);
  const reload = useCallback(() => setTurn((t) => t + 1), []);
  return { data, error, reload, setData };
}
