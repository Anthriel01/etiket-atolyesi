import { Check } from "lucide-react";

export function DonePanel(props: { done: boolean; disabled: boolean; onFinish: () => void; onToggle: () => void }) {
  return (
    <div className="shrink-0 border-t border-line p-2">
      {props.done && (
        <div className="mb-1 flex h-8 items-center justify-between pl-1.5 text-[14px]">
          <span className="flex items-center gap-1.5 text-done">
            <Check size={16} /> Bu görsel tamam
          </span>
          <button className="btn btn-quiet h-8 px-2 text-[14px]" title="Tamam işaretini kaldır (T)" onClick={props.onToggle}>
            Kaldır
          </button>
        </div>
      )}
      <button className="btn btn-main w-full" disabled={props.disabled} onClick={props.onFinish}>
        {props.done ? "Sonrakine geç" : "Tamam, sonrakine geç"} <kbd>Enter</kbd>
      </button>
    </div>
  );
}
