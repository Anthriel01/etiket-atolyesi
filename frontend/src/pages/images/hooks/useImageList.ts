import { useCallback, useMemo, useSyncExternalStore } from "react";
import { useAsync } from "@/lib/useAsync";
import { imagesApi } from "../data/api";
import type { LabelStore } from "../data/LabelStore";

/** The project's images. Labels edited here since the last load override what the server listed. */
export function useImageList(projectId: string, store: LabelStore) {
  const load = useCallback(
    async (signal: AbortSignal) => ({ at: Date.now(), items: await imagesApi.images(projectId, signal) }),
    [projectId],
  );
  const { data, error, reload } = useAsync(load);
  const version = useSyncExternalStore(store.subscribe, store.version);
  const images = useMemo(
    () =>
      data?.items.map((item) => {
        const doc = store.doc(item.name);
        if (!doc || (doc.state === "clean" && doc.touched < data.at)) return item;
        const boxes = doc.history.present.length;
        return doc.done === item.done && boxes === item.boxes ? item : { ...item, done: doc.done, boxes };
      }) ?? null,
    [data, store, version],
  );
  return { images, error, reload };
}
