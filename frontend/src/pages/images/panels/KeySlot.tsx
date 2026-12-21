import { useState } from "react";
import { keyLabel, letterOf } from "../model/shortcuts";
import type { Group } from "../model/types";

/** Click it, press a letter: that letter now drops a box of this group under the mouse. */
export function KeySlot({ group, onAssign }: { group: Group; onAssign: (key: string) => void }) {
  const [listening, setListening] = useState(false);
  return (
    <input
      readOnly
      value={listening ? "" : keyLabel(group.key)}
      placeholder={listening ? "…" : "tuş"}
      aria-label={`${group.name} için kutu tuşu`}
      title={
        group.key
          ? `${keyLabel(group.key)}: imlecin yerine ${group.name} kutusu koyar. Değiştirmek için tıkla, kaldırmak için Delete.`
          : "Tıkla ve bir harfe bas: o harf imlecin yerine bu gruptan hazır kutu koyar."
      }
      className={`h-7 w-9 shrink-0 cursor-pointer rounded-md border text-center text-[13px] caret-transparent outline-none placeholder:text-[11px] placeholder:text-muted ${
        listening ? "border-pen" : group.key ? "border-muted text-text" : "border-dashed border-line hover:border-muted"
      }`}
      onFocus={() => setListening(true)}
      onBlur={() => setListening(false)}
      onKeyDown={(e) => {
        if (e.key === "Tab") return;
        e.preventDefault();
        const letter = e.ctrlKey || e.metaKey || e.altKey ? null : letterOf(e.key);
        if (letter) onAssign(letter);
        else if (e.key === "Delete" || e.key === "Backspace") onAssign("");
        else if (e.key !== "Escape") return;
        e.currentTarget.blur();
      }}
    />
  );
}
