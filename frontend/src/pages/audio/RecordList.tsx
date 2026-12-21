import { Check, Flag, Search } from "lucide-react";
import { useEffect, useRef } from "react";
import { clockText } from "./timing";
import type { Item, Status } from "./types";

const FILTERS: [Status | "", string][] = [
  ["", "Tümü"],
  ["open", "Bekleyen"],
  ["done", "Tamam"],
  ["flagged", "Sorunlu"],
];

export function RecordList(props: {
  items: Item[] | null;
  total: number;
  hasBefore: boolean;
  loads: number;
  error: string | null;
  selected: string | null;
  status: Status | "";
  query: string;
  onStatus: (s: Status | "") => void;
  onQuery: (q: string) => void;
  onSelect: (key: string) => void;
  onGrow: (down: boolean) => void;
}) {
  const { items, selected, onGrow } = props;
  const end = useRef<HTMLLIElement>(null);
  const active = useRef<HTMLButtonElement>(null);
  const grow = useRef(onGrow);
  grow.current = onGrow;

  useEffect(() => {
    if (!end.current) return;
    const watch = new IntersectionObserver((e) => e[0].isIntersecting && grow.current(true), { rootMargin: "600px" });
    watch.observe(end.current);
    return () => watch.disconnect();
  }, [items?.length]);

  // Braces matter: recent Chrome returns a promise here, which React would call as a cleanup.
  useEffect(() => {
    active.current?.scrollIntoView({ block: "nearest" });
  }, [selected, props.loads]);

  return (
    <aside className="flex w-[300px] shrink-0 flex-col border-r border-line">
      <div className="space-y-2 p-3">
        <label className="relative block">
          <Search size={16} className="pointer-events-none absolute top-2.5 left-3 text-muted" />
          <input
            className="field pl-9"
            placeholder="Metinde ya da adda ara"
            aria-label="Ara"
            value={props.query}
            onChange={(e) => props.onQuery(e.target.value)}
          />
        </label>
        <div className="flex gap-1" role="group" aria-label="Durum süzgeci">
          {FILTERS.map(([value, label]) => (
            <button
              key={value}
              aria-pressed={props.status === value}
              className="flex-1 rounded-md py-1 text-[13px] text-muted hover:text-text aria-pressed:bg-raised aria-pressed:text-text"
              onClick={() => props.onStatus(value)}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
      <ul className="min-h-0 flex-1 overflow-y-auto border-t border-line">
        {props.error && <li className="p-3 text-flag">{props.error}</li>}
        {items?.length === 0 && <li className="p-3 text-muted">Bu süzgeçte kayıt yok.</li>}
        {props.hasBefore && (
          <li>
            <button className="w-full py-2 text-[13px] text-muted hover:text-text" onClick={() => onGrow(false)}>
              Önceki kayıtları göster
            </button>
          </li>
        )}
        {items?.map((i) => (
          <li key={i.key} className="[contain-intrinsic-size:auto_64px] [content-visibility:auto]">
            <button
              ref={i.key === selected ? active : undefined}
              aria-current={i.key === selected || undefined}
              className="block w-full border-l-2 border-transparent px-3 py-2 text-left hover:bg-surface aria-[current]:border-pen aria-[current]:bg-raised"
              onClick={() => props.onSelect(i.key)}
            >
              <span className="flex items-center gap-2 text-[13px] text-muted">
                <span>{i.index + 1}</span>
                <span className="min-w-0 flex-1 truncate" title={i.title}>
                  {i.title}
                </span>
                {i.pending && <span className="size-1.5 rounded-full bg-pen" title="Dosyaya işlenmeyi bekliyor" />}
                {i.status === "done" && <Check size={14} className="text-done" aria-label="Tamam" />}
                {i.status === "flagged" && <Flag size={14} className="text-flag" aria-label="Sorunlu" />}
                {i.duration !== null && <span>{clockText(i.duration)}</span>}
              </span>
              <span className={`mt-0.5 line-clamp-1 ${i.preview ? "" : "text-muted"}`}>{i.preview || "Transkript yok"}</span>
            </button>
          </li>
        ))}
        <li ref={end} className="h-px" />
      </ul>
    </aside>
  );
}
