import { Pencil, Plus } from "lucide-react";
import { useState, type RefObject } from "react";
import { findByName, nextColor } from "../model/groups";
import type { Group } from "../model/types";
import { GroupEditor } from "./GroupEditor";
import { KeySlot } from "./KeySlot";

/** Groups double as the brush: the marked one gets new boxes, or the selected box changes to it. */
export function GroupPanel(props: {
  groups: Group[];
  ready: boolean;
  currentId: string | null;
  counts: Map<string, number>;
  mode: "brush" | "box" | "waiting";
  nameField: RefObject<HTMLInputElement | null>;
  onPick: (group: Group) => void;
  onAdd: (name: string, color: string) => Promise<boolean>;
  onAssign: (group: Group, key: string) => void;
  onUpdate: (group: Group) => Promise<boolean>;
  onRemove: (group: Group) => Promise<boolean>;
  onCancel: () => void;
}) {
  const { groups, mode } = props;
  const [name, setName] = useState("");
  const [picked, setPicked] = useState<string | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const color = picked ?? nextColor(groups);

  const add = async () => {
    const wanted = name.trim();
    if (!wanted || busy) return;
    const existing = findByName(groups, wanted);
    if (existing) props.onPick(existing);
    else {
      setBusy(true);
      const ok = await props.onAdd(wanted, color);
      setBusy(false);
      if (!ok) return;
    }
    setName("");
    setPicked(null);
    props.nameField.current?.blur();
  };

  return (
    <section aria-label="Gruplar" className="flex max-h-[55%] shrink-0 flex-col border-b border-line">
      <header className="px-3 pt-2.5 pb-1.5">
        <h2 className="font-semibold">Gruplar</h2>
        <p className={`text-[13px] ${mode === "brush" ? "text-muted" : "text-pen"}`}>{HINT[mode]}</p>
      </header>
      <ul className="min-h-0 overflow-y-auto px-1.5">
        {groups.map((g, i) =>
          editing === g.id ? (
            <li key={g.id}>
              <GroupEditor
                group={g}
                taken={(n) => (findByName(groups, n)?.id ?? g.id) !== g.id}
                onSave={async (next) => (await props.onUpdate(next)) && setEditing(null)}
                onRemove={async () => (await props.onRemove(g)) && setEditing(null)}
                onClose={() => setEditing(null)}
              />
            </li>
          ) : (
            <li key={g.id} className="group flex items-center">
              <button
                aria-pressed={g.id === props.currentId}
                onClick={() => props.onPick(g)}
                className="flex h-9 min-w-0 flex-1 items-center gap-2.5 rounded-md px-1.5 text-left hover:bg-surface aria-pressed:bg-raised"
              >
                <span className="size-4 shrink-0 rounded-[4px]" style={{ background: g.color }} />
                <span className="truncate">{g.name}</span>
                {props.counts.has(g.id) && <span className="text-[13px] text-muted">{props.counts.get(g.id)}</span>}
                {i < 9 && <kbd className="ml-auto">{i + 1}</kbd>}
              </button>
              <span className="ml-1.5">
                <KeySlot group={g} onAssign={(key) => props.onAssign(g, key)} />
              </span>
              <button
                aria-label={`${g.name} grubunu düzenle`}
                title="Adını, rengini ya da hazır kutu boyutunu değiştir"
                onClick={() => setEditing(g.id)}
                className="grid h-9 w-7 shrink-0 place-items-center rounded-md text-muted opacity-0 group-hover:opacity-100 hover:text-text focus-visible:opacity-100"
              >
                <Pencil size={15} />
              </button>
            </li>
          ),
        )}
      </ul>
      <form
        className="flex items-center gap-2 p-2"
        onSubmit={(e) => {
          e.preventDefault();
          void add();
        }}
      >
        <label className="relative size-9 shrink-0 cursor-pointer rounded-md border border-line" style={{ background: color }} title="Grubun rengi">
          <input type="color" aria-label="Yeni grubun rengi" className="absolute inset-0 size-full cursor-pointer opacity-0" value={color} onChange={(e) => setPicked(e.target.value)} />
        </label>
        <input
          ref={props.nameField}
          className="field"
          placeholder={groups.length ? "Yeni grup (G)" : "İlk grup, ör. drone"}
          aria-label="Yeni grup adı"
          maxLength={60}
          disabled={!props.ready}
          value={name}
          onChange={(e) => setName(e.target.value)}
          onKeyDown={(e) => {
            if (e.key !== "Escape") return;
            e.currentTarget.blur();
            setName("");
            props.onCancel();
          }}
        />
        <button className="btn btn-icon" aria-label="Grubu ekle" disabled={!name.trim() || busy}>
          <Plus size={16} />
        </button>
      </form>
    </section>
  );
}

const HINT = {
  brush: "Yeni kutular işaretli gruba girer.",
  box: "Seçtiğin grup, seçili kutuya verilir.",
  waiting: "Çizdiğin kutu için bir grup adı yaz.",
};
