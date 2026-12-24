import { X } from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";

export function Dialog(props: { title: string; onClose: () => void; children: ReactNode; footer?: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
    // showModal focuses the first control, which is the close button.
    ref.current?.querySelector<HTMLElement>("[data-autofocus]")?.focus();
  }, []);
  return (
    <dialog
      ref={ref}
      onClose={props.onClose}
      onKeyDown={(e) => e.stopPropagation()}
      onPointerDown={(e) => e.target === ref.current && ref.current.close()}
      className="m-auto w-[min(640px,calc(100vw-32px))] rounded-md border border-line bg-surface p-0 text-text"
    >
      <div className="flex max-h-[min(720px,calc(100dvh-48px))] flex-col">
        <header className="flex items-center justify-between border-b border-line py-2 pr-2 pl-4">
          <h2 className="text-lg font-semibold">{props.title}</h2>
          <button className="btn btn-quiet btn-icon" aria-label="Kapat" onClick={() => ref.current?.close()}>
            <X size={18} />
          </button>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto p-4">{props.children}</div>
        {props.footer && <footer className="flex justify-end gap-2 border-t border-line p-3">{props.footer}</footer>}
      </div>
    </dialog>
  );
}
