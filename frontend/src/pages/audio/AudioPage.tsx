import { useCallback } from "react";
import { http, url } from "@/lib/api";
import { useAsync } from "@/lib/useAsync";
import { SourcesPage } from "./SourcesPage";
import type { Source } from "./types";
import { Workspace } from "./Workspace";

export function AudioPage({ sourceId }: { sourceId?: string }) {
  // Reload the list whenever the user comes back to it, so counts are fresh.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const load = useCallback((s: AbortSignal) => http.get<Source[]>(url("/audio/sources"), s), [sourceId]);
  const { data, error, reload, setData } = useAsync(load);
  const update = useCallback(
    (next: Source) => setData((all) => all?.map((s) => (s.id === next.id ? next : s)) ?? null),
    [setData],
  );
  const source = data?.find((s) => s.id === sourceId);
  if (source && !source.error) return <Workspace key={source.id} source={source} onSource={update} />;
  return <SourcesPage sources={data} error={error} onChanged={reload} />;
}
