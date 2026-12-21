import { http, url } from "@/lib/api";

export type LiveMode = "auto" | "step";

export type LiveState = {
  project_id: string;
  mode: LiveMode;
  limit: number | null;
  phase: "working" | "review" | "finished" | "stopped";
  /** null until an agent joins. */
  author: string | null;
  current: string | null;
  last: string | null;
  /** Boxes the agent put on `last`. */
  placed: number;
  labelled: string[];
  /** Images where the agent found nothing. */
  empty: number;
  left: number;
  /** Seconds since the agent was last heard. */
  silent: number | null;
};

export const liveApi = {
  state: () => http.get<LiveState | null>(url("/live")),
  start: (project_id: string, mode: LiveMode, limit: number | null) =>
    http.post<LiveState>(url("/live"), { project_id, mode, limit }),
  advance: () => http.post<LiveState>(url("/live/next")),
  stop: () => http.post<LiveState>(url("/live/stop")),
  prompt: () => http.get<{ text: string }>(url("/live/prompt")),
};

export const isActive = (s: LiveState | null) => s?.phase === "working" || s?.phase === "review";
