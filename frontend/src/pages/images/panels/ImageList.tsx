import { Check, ImagePlus } from "lucide-react";
import { memo, useEffect, useRef } from "react";
import { Progress } from "@/ui/Progress";
import { passes, type Filter } from "../model/navigation";
import type { ImageItem } from "../model/types";

const FILTERS: [Filter, string, string][] = [
  ["all", "Hepsi", "Bütün görseller"],
  ["open", "Kalan", "Tamam işareti olmayanlar"],
  ["review", "Kontrol", "Kutusu olan ama tamam işareti olmayanlar, ör. ajanın etiketledikleri"],
];

export function ImageList(props: {
  images: ImageItem[];
  current: string | null;
  filter: Filter;
  onFilter: (filter: Filter) => void;
  onPick: (name: string) => void;
  onAdd: () => void;
}) {
  const { images, current, filter, onPick } = props;
  const list = useRef<HTMLUListElement>(null);
  const done = images.filter((i) => i.done).length;
  const shown = images.filter((i) => passes(i, filter) || i.name === current);

  useEffect(() => {
    list.current?.querySelector("[aria-current=true]")?.scrollIntoView({ block: "nearest" });
  }, [current, filter]);

  return (
    <aside aria-label="Görseller" className="flex w-56 shrink-0 flex-col border-r border-line">
      <header className="flex flex-col gap-2 p-2.5">
        <div className="flex items-center justify-between">
          <p className="text-[13px] text-muted">
            <span className="text-text">{done}</span> / {images.length} tamam
          </p>
          <button className="btn btn-quiet btn-icon -my-1 -mr-1" aria-label="Görsel ekle" title="Görsel ekle" onClick={props.onAdd}>
            <ImagePlus size={17} />
          </button>
        </div>
        <Progress done={done} total={images.length} />
        <div className="grid grid-cols-3 rounded-md border border-line p-0.5 text-[13px]">
          {FILTERS.map(([value, label, hint]) => (
            <button
              key={value}
              title={hint}
              aria-pressed={filter === value}
              onClick={() => props.onFilter(value)}
              className="h-7 rounded-md text-muted aria-pressed:bg-raised aria-pressed:text-text"
            >
              {label}
            </button>
          ))}
        </div>
      </header>
      <ul ref={list} className="min-h-0 flex-1 overflow-y-auto px-1.5 pb-2">
        {shown.map((i) => (
          <Row key={i.name} item={i} current={i.name === current} onPick={onPick} />
        ))}
      </ul>
    </aside>
  );
}

const Row = memo(function Row({ item, current, onPick }: { item: ImageItem; current: boolean; onPick: (name: string) => void }) {
  // Camera and frame names differ at the end, so the end always stays visible.
  const cut = Math.max(0, item.name.length - 11);
  return (
    <li style={{ contentVisibility: "auto", containIntrinsicSize: "auto 32px" }}>
      <button
        aria-current={current}
        title={item.name}
        onClick={() => onPick(item.name)}
        className="flex h-8 w-full items-center gap-2 rounded-md px-1.5 text-left text-[14px] text-muted hover:bg-surface aria-[current=true]:bg-raised aria-[current=true]:text-text"
      >
        <span className="grid w-4 shrink-0 place-items-center">
          {item.done && <Check size={15} className="text-done" aria-label="Tamam" />}
        </span>
        <span className="flex min-w-0 flex-1">
          <span className="truncate whitespace-pre">{item.name.slice(0, cut)}</span>
          <span className="shrink-0 whitespace-pre">{item.name.slice(cut)}</span>
        </span>
        {item.boxes > 0 && <span className="shrink-0 text-[13px]">{item.boxes}</span>}
      </button>
    </li>
  );
});
