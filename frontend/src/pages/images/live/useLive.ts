import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { errorText } from "@/lib/api";
import { isActive, liveApi, type LiveMode, type LiveState } from "./api";

const POLL = 400;

/** The live session of this project. `onOpen` and `onLabelled` let the page follow the agent. */
export function useLive(projectId: string, follow: { onOpen: (name: string) => void; onLabelled: (name: string) => void }) {
  const [live, setLive] = useState<LiveState | null>(null);
  const latest = useRef(follow);
  useEffect(() => {
    latest.current = follow;
  });
  const active = isActive(live);

  // A session that is already running, for example after a page reload.
  useEffect(() => {
    let gone = false;
    liveApi.state().then(
      (s) => !gone && s?.project_id === projectId && isActive(s) && setLive(s),
      () => {},
    );
    return () => {
      gone = true;
    };
  }, [projectId]);

  useEffect(() => {
    if (!active) return;
    let timer: ReturnType<typeof setTimeout>;
    let gone = false;
    const tick = async () => {
      const s = await liveApi.state().catch(() => undefined);
      if (gone) return;
      if (s !== undefined) setLive(s);
      timer = setTimeout(tick, POLL);
    };
    timer = setTimeout(tick, POLL);
    return () => {
      gone = true;
      clearTimeout(timer);
    };
  }, [active]);

  const current = live?.current ?? null;
  const count = live?.labelled.length ?? 0;
  const last = live?.last ?? null;
  useEffect(() => {
    if (count && last) latest.current.onLabelled(last);
  }, [count, last]);
  useEffect(() => {
    if (current) latest.current.onOpen(current);
  }, [current]);

  const run = useCallback(async (job: () => Promise<LiveState>) => {
    try {
      setLive(await job());
      return true;
    } catch (e) {
      toast.error(errorText(e));
      return false;
    }
  }, []);

  return {
    live,
    active,
    start: (mode: LiveMode, limit: number | null) => run(() => liveApi.start(projectId, mode, limit)),
    advance: () => run(liveApi.advance),
    stop: () => run(liveApi.stop),
    dismiss: () => setLive(null),
  };
}
