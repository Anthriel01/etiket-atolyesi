import { useCallback, useEffect, useRef, useState } from "react";
import { errorText, http, url } from "./api";

export type Job = {
  id: string;
  kind: "pull" | "send";
  state: "running" | "done" | "failed" | "cancelled";
  done: number;
  total: number;
  path: string;
  kept: number;
  message: string;
};

const POLL = 400;

/** Follows one copy between this computer and a folder such as Google Drive. */
export function useTransfer(onDone?: (job: Job) => void) {
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<string | null>(null);
  const finished = useRef(onDone);
  useEffect(() => {
    finished.current = onDone;
  });

  const id = job?.state === "running" ? job.id : null;
  useEffect(() => {
    if (!id) return;
    let gone = false;
    let timer: ReturnType<typeof setTimeout>;
    const look = async () => {
      try {
        const now = await http.get<Job>(url(`/transfer/${id}`));
        if (gone) return;
        setJob(now);
        if (now.state === "done") finished.current?.(now);
        if (now.state !== "running") return;
      } catch (e) {
        if (!gone) setError(errorText(e));
      }
      timer = setTimeout(look, POLL);
    };
    timer = setTimeout(look, 100);
    return () => {
      gone = true;
      clearTimeout(timer);
    };
  }, [id]);

  const start = useCallback(async (what: "pull" | "send", body: object) => {
    setError(null);
    setJob(null);
    try {
      setJob(await http.post<Job>(url(`/transfer/${what}`), body));
    } catch (e) {
      setError(errorText(e));
    }
  }, []);
  const cancel = useCallback(() => id && void http.post(url(`/transfer/${id}/cancel`)).catch(() => {}), [id]);

  return { job, start, cancel, running: job?.state === "running", error: error ?? (job?.state === "failed" ? job.message : null) };
}

export const megabytes = (bytes: number) => `${(bytes / 1048576).toLocaleString("tr", { maximumFractionDigits: 1 })} MB`;

export const inside = (path: string, folder: string) => {
  const flat = (p: string) => p.replace(/\\/g, "/").replace(/\/+$/, "").toLowerCase();
  return flat(path) === flat(folder) || flat(path).startsWith(`${flat(folder)}/`);
};
