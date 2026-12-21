import { useCallback, useEffect, useState } from "react";
import { errorText } from "@/lib/api";
import { imagesApi } from "../data/api";
import type { LabelStore } from "../data/LabelStore";
import { loadPixels } from "../data/pixels";

/**
 * The image on the canvas. It follows `wanted` only once pixels and labels are both ready,
 * so the previous image stays up instead of a flash of black.
 */
export function useShownImage(projectId: string, store: LabelStore, wanted: string | null) {
  const [shown, setShown] = useState<string | null>(null);
  const [failed, setFailed] = useState<{ name: string; message: string } | null>(null);
  const [turn, setTurn] = useState(0);

  useEffect(() => {
    if (!wanted) return;
    const ctl = new AbortController();
    setFailed(null);
    Promise.all([store.open(wanted, ctl.signal), loadPixels(imagesApi.fileUrl(projectId, wanted))]).then(
      () => !ctl.signal.aborted && setShown(wanted),
      (e) => !ctl.signal.aborted && setFailed({ name: wanted, message: errorText(e) }),
    );
    return () => ctl.abort();
  }, [projectId, store, wanted, turn]);

  const retry = useCallback(() => setTurn((t) => t + 1), []);
  const error = failed && failed.name === wanted ? failed.message : null;
  return { shown, error, retry };
}
