import { useCallback } from "react";
import { useAsync } from "@/lib/useAsync";
import { Dialog } from "./Dialog";

export type Finding = {
  id: string;
  title: string;
  hint: string;
  total: number;
  items: { key: string; label: string; detail: string }[];
};

/** Possible mistakes, grouped by kind. Choosing one closes the list and opens that record. */
export function ScanDialog(props: { load: (s: AbortSignal) => Promise<Finding[]>; clean: string; onPick: (key: string) => void; onClose: () => void }) {
  const { load, onPick } = props;
  // The scan runs once per opening, whatever the page around it does.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const { data, error } = useAsync(useCallback(load, []));
  return (
    <Dialog title="Hata taraması" onClose={props.onClose}>
      {error && <p className="text-flag">{error}</p>}
      {!data && !error && <p className="text-muted">Taranıyor…</p>}
      {data?.length === 0 && <p className="text-done">{props.clean}</p>}
      {data?.map((f, i) => (
        <details key={f.id} open={i === 0} className="border-b border-line py-2 last:border-0">
          <summary className="flex cursor-pointer items-baseline gap-2 py-1">
            <span className="font-semibold">{f.title}</span>
            <span className="text-muted">{f.total}</span>
          </summary>
          <p className="mb-1 text-[14px] text-muted">{f.hint}</p>
          <ul>
            {f.items.map((item, n) => (
              <li key={`${item.key}-${n}`}>
                <button
                  className="flex w-full items-baseline gap-3 rounded-md px-2 py-1.5 text-left hover:bg-raised"
                  onClick={() => onPick(item.key)}
                >
                  <span className="w-64 shrink-0 truncate" title={item.label}>
                    {item.label}
                  </span>
                  <span className="min-w-0 flex-1 truncate text-[14px] text-muted" title={item.detail}>
                    {item.detail}
                  </span>
                </button>
              </li>
            ))}
          </ul>
          {f.total > f.items.length && <p className="px-2 text-[13px] text-muted">İlk {f.items.length} tanesi gösteriliyor.</p>}
        </details>
      ))}
    </Dialog>
  );
}
