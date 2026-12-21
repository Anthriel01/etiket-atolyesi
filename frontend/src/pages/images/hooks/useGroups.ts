import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { errorText } from "@/lib/api";
import { useAsync } from "@/lib/useAsync";
import { imagesApi } from "../data/api";
import { recall, remember } from "../data/memory";
import type { Group } from "../model/types";

const NONE: Group[] = [];

/** Groups of a project plus the one new boxes get. The choice survives images and restarts. */
export function useGroups(projectId: string) {
  const load = useCallback((s: AbortSignal) => imagesApi.groups(projectId, s), [projectId]);
  const { data, error, reload, setData } = useAsync(load);
  const groups = data ?? NONE;
  const latest = useRef(groups);
  useEffect(() => {
    latest.current = groups;
  }, [groups]);

  const [chosen, setChosen] = useState(() => recall(projectId, "group"));
  const active = groups.find((g) => g.id === chosen) ?? groups[0] ?? null;
  const choose = (id: string) => {
    setChosen(id);
    remember(projectId, "group", id);
  };

  // The server replaces the whole list, so changes go one after another.
  const queue = useRef<Promise<unknown>>(Promise.resolve());
  const change = (edit: (groups: Group[]) => Group[]): Promise<boolean> => {
    const job = queue.current.then(async () => {
      try {
        const saved = await imagesApi.saveGroups(projectId, edit(latest.current));
        latest.current = saved;
        setData(saved);
        return true;
      } catch (e) {
        toast.error(errorText(e));
        return false;
      }
    });
    queue.current = job;
    return job;
  };

  return { groups, ready: data !== null, error, reload, active, choose, change };
}
