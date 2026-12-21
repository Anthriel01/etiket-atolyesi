import { Trash2 } from "lucide-react";
import { useState } from "react";
import { COLORS } from "../model/groups";
import type { Group } from "../model/types";

const percent = (v: number | null) => (v === null ? "" : String(Math.round(v * 1000) / 10).replace(".", ","));

/** null when empty, NaN when it is not a usable percentage. */
const share = (text: string): number | null => {
  if (!text.trim()) return null;
  const v = Number(text.replace(",", "."));
  return v >= 0.1 && v <= 100 ? v / 100 : NaN;
};

export function GroupEditor(props: {
  group: Group;
  taken: (name: string) => boolean;
  onSave: (group: Group) => void;
  onRemove: () => void;
  onClose: () => void;
}) {
  const [name, setName] = useState(props.group.name);
  const [color, setColor] = useState(props.group.color);
  const [w, setW] = useState(percent(props.group.w));
  const [h, setH] = useState(percent(props.group.h));
  const clash = props.taken(name);
  const size = { w: share(w), h: share(h) };
  const badSize = Number.isNaN(size.w) || Number.isNaN(size.h) || (size.w === null) !== (size.h === null);
  return (
    <form
      className="my-1 flex flex-col gap-2 rounded-md border border-line bg-surface p-2"
      onKeyDown={(e) => e.key === "Escape" && props.onClose()}
      onSubmit={(e) => {
        e.preventDefault();
        if (name.trim() && !clash && !badSize) props.onSave({ ...props.group, ...size, name: name.trim(), color });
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
      <fieldset className="text-[13px]">
        <legend className="text-muted">Hazır kutu, görselin yüzdesi (en × boy)</legend>
        <div className="mt-1 flex items-center gap-1.5">
          <input className="field h-8 px-2" inputMode="decimal" aria-label="En, yüzde" placeholder="son" value={w} onChange={(e) => setW(e.target.value)} />
          ×
          <input className="field h-8 px-2" inputMode="decimal" aria-label="Boy, yüzde" placeholder="son" value={h} onChange={(e) => setH(e.target.value)} />
        </div>
        <p className={`mt-1 ${badSize ? "text-flag" : "text-muted"}`}>
          {badSize ? "İkisine de 0,1 ile 100 arası bir sayı yaz ya da ikisini de boş bırak." : "Boşsa bu grupta son çizdiğin boyut kullanılır."}
        </p>
      </fieldset>
      <div className="flex gap-2">
        <button className="btn btn-main h-8" disabled={!name.trim() || clash || badSize}>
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
