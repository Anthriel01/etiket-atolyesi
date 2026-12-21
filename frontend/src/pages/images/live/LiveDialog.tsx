import { useState, type ReactNode } from "react";
import { Dialog } from "@/ui/Dialog";
import type { LiveMode } from "./api";

export function LiveDialog(props: {
  /** Images without boxes that are not marked done. */
  waiting: number;
  groups: string[];
  onStart: (mode: LiveMode, limit: number | null) => Promise<boolean>;
  onClose: () => void;
}) {
  const [mode, setMode] = useState<LiveMode>("auto");
  const [endless, setEndless] = useState(false);
  const [count, setCount] = useState("10");
  const [busy, setBusy] = useState(false);
  const limit = Number(count);
  const badCount = mode === "auto" && !endless && !(Number.isInteger(limit) && limit >= 1);
  const ready = props.waiting > 0 && props.groups.length > 0;

  const start = async () => {
    setBusy(true);
    if (await props.onStart(mode, mode === "auto" && !endless ? limit : null)) props.onClose();
    else setBusy(false);
  };

  return (
    <Dialog
      title="Ajanla etiketle"
      onClose={props.onClose}
      footer={
        <button className="btn btn-main" disabled={!ready || badCount || busy} onClick={start}>
          Oturumu başlat
        </button>
      }
    >
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-2 text-muted">Ajan görselleri bu ekranda, gözünün önünde etiketler.</legend>
        <Choice on={mode === "auto"} onPick={() => setMode("auto")} title="Otomatik" text="Arka arkaya etiketler, sen sonunda kontrol edersin.">
          <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-2">
            <label className="flex items-center gap-2">
              <input type="radio" name="limit" className="accent-pen" checked={!endless} onChange={() => setEndless(false)} />
              <input
                className="field h-8 w-20 px-2"
                inputMode="numeric"
                aria-label="Görsel sayısı"
                value={count}
                onFocus={() => setEndless(false)}
                onChange={(e) => setCount(e.target.value)}
              />
              görsel
            </label>
            <label className="flex items-center gap-2">
              <input type="radio" name="limit" className="accent-pen" checked={endless} onChange={() => setEndless(true)} />
              Ben durdurana kadar
            </label>
          </div>
        </Choice>
        <Choice on={mode === "step"} onPick={() => setMode("step")} title="Tek tek" text="Birini etiketler ve bekler. Kontrol edip Enter'a basınca sıradakine geçer." />
      </fieldset>
      <p className={`mt-4 text-[14px] ${ready ? "text-muted" : "text-flag"}`}>
        {!props.groups.length
          ? "Önce en az bir grup oluştur. Ajan yalnız senin gruplarınla etiketler."
          : !props.waiting
            ? "Kutusuz görsel kalmadı."
            : `${props.waiting} kutusuz görsel var. Gruplar: ${props.groups.join(", ")}. Kutusu olan ya da tamam işaretli görsellere dokunmaz.`}
      </p>
    </Dialog>
  );
}

function Choice(props: { on: boolean; onPick: () => void; title: string; text: string; children?: ReactNode }) {
  return (
    <div className={`rounded-md border p-3 ${props.on ? "border-pen" : "border-line"}`}>
      <label className="flex cursor-pointer items-start gap-2.5">
        <input type="radio" name="mode" className="mt-1 accent-pen" checked={props.on} onChange={props.onPick} />
        <span>
          <span className="block font-semibold">{props.title}</span>
          <span className="text-muted">{props.text}</span>
        </span>
      </label>
      {props.on && props.children && <div className="pl-6">{props.children}</div>}
    </div>
  );
}
