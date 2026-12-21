import { Trash2 } from "lucide-react";
import { useState } from "react";
import { COLORS } from "../model/groups";
import type { Group } from "../model/types";

export function GroupEditor(props: {
  group: Group;
  taken: (name: string) => boolean;
  onSave: (group: Group) => void;
  onRemove: () => void;
  onClose: () => void;
}) {
  const [name, setName] = useState(props.group.name);
  const [color, setColor] = useState(props.group.color);
  const clash = props.taken(name);
  return (
    <form
      className="my-1 flex flex-col gap-2 rounded-md border border-line bg-surface p-2"
      onKeyDown={(e) => e.key === "Escape" && props.onClose()}
      onSubmit={(e) => {
        e.preventDefault();
        if (name.trim() && !clash) props.onSave({ ...props.group, name: name.trim(), color });
      }}
    >
      <input className="field" aria-label="Grup adı" autoFocus maxLength={60} value={name} onChange={(e) => setName(e.target.value)} />
      {clash && <p className="text-[13px] text-flag">Bu adda bir grup zaten var.</p>}
      <div className="flex flex-wrap gap-1.5">
        {COLORS.map((c) => (
          <button
            key={c}
            type="button"
            aria-label={`Renk ${c}`}
            aria-pressed={c === color}
            onClick={() => setColor(c)}
            className="size-6 rounded-[4px] aria-pressed:outline-2 aria-pressed:outline-offset-2 aria-pressed:outline-text"
            style={{ background: c }}
          />
        ))}
        <label className="relative flex h-6 cursor-pointer items-center gap-1.5 rounded-[4px] border border-line px-1.5 text-[13px] text-muted">
          <span className="size-3 rounded-[2px]" style={{ background: color }} />
          Başka renk
          <input type="color" className="absolute inset-0 size-full cursor-pointer opacity-0" aria-label="Başka renk" value={color} onChange={(e) => setColor(e.target.value)} />
        </label>
      </div>
      <div className="flex gap-2">
        <button className="btn btn-main h-8" disabled={!name.trim() || clash}>
          Kaydet
        </button>
        <button type="button" className="btn btn-quiet h-8" onClick={props.onClose}>
          Vazgeç
        </button>
        <button type="button" className="btn btn-quiet btn-icon ml-auto h-8" aria-label="Grubu sil" title="Grubu sil" onClick={props.onRemove}>
          <Trash2 size={16} />
        </button>
      </div>
    </form>
  );
}
