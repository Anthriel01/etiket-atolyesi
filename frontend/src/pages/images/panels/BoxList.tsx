import { X } from "lucide-react";
import { groupOf } from "../model/groups";
import type { Box, Group, Size } from "../model/types";

export function BoxList(props: {
  boxes: Box[];
  groups: Group[];
  image: Size;
  selectedId: string | null;
  hoverId: string | null;
  onSelect: (box: Box) => void;
  onHover: (id: string | null) => void;
  onRemove: (id: string) => void;
}) {
  const { boxes, image } = props;
  return (
    <section aria-label="Bu görseldeki kutular" className="flex min-h-0 flex-1 flex-col">
      <h2 className="px-3 pt-2.5 pb-1.5 font-semibold">
        Kutular {boxes.length > 0 && <span className="font-normal text-muted">{boxes.length}</span>}
      </h2>
      {boxes.length === 0 && (
        <p className="px-3 text-[13px] text-muted">Nesnenin çevresine sürükleyerek kutu çiz. Boş görseli kutusuz tamamlayabilirsin.</p>
      )}
      <ul className="min-h-0 flex-1 overflow-y-auto px-1.5 pb-2" onPointerLeave={() => props.onHover(null)}>
        {boxes.map((box) => {
          const group = groupOf(props.groups, box.group_id);
          return (
            <li
              key={box.id}
              data-on={box.id === props.selectedId || undefined}
              data-hover={box.id === props.hoverId || undefined}
              className="group flex h-8 items-center rounded-md data-hover:bg-surface data-on:bg-raised"
              onPointerEnter={() => props.onHover(box.id)}
            >
              <button
                aria-pressed={box.id === props.selectedId}
                onClick={() => props.onSelect(box)}
                className="flex h-full min-w-0 flex-1 items-center gap-2.5 rounded-md px-1.5 text-left"
              >
                <span className="size-3.5 shrink-0 rounded-[3px] border-2" style={{ borderColor: group.color }} />
                <span className="truncate">{group.name}</span>
                <span className="ml-auto shrink-0 text-[13px] text-muted">
                  {Math.round(box.w * image.width)} × {Math.round(box.h * image.height)}
                </span>
              </button>
              <button
                aria-label={`${group.name} kutusunu sil`}
                onClick={() => props.onRemove(box.id)}
                className="grid size-8 shrink-0 place-items-center rounded-md text-muted opacity-0 group-hover:opacity-100 hover:text-flag focus-visible:opacity-100"
              >
                <X size={15} />
              </button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
