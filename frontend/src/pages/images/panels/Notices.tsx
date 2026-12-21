import { ImagePlus } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";

export function Notice({ children }: { children: ReactNode }) {
  return (
    <div className="absolute inset-0 grid place-items-center p-6">
      <div className="max-w-md">{children}</div>
    </div>
  );
}

export function EmptyFolder(props: { path?: string; busy: boolean; onAdd: () => void }) {
  return (
    <Notice>
      <h2 className="mb-1 text-lg font-semibold">Bu klasörde henüz görsel yok</h2>
      <p className="text-muted">Fotoğrafları bu pencereye sürükleyip bırak ya da klasöre kopyala. Pencereye döndüğünde liste yenilenir.</p>
      {props.path && <p className="mt-2 text-[13px] break-all text-muted">{props.path}</p>}
      <button className="btn btn-main mt-4" disabled={props.busy} onClick={props.onAdd}>
        <ImagePlus size={17} /> Görsel seç
      </button>
    </Notice>
  );
}

export function DropHint() {
  return (
    <div className="pointer-events-none absolute inset-0 z-20 grid place-items-center border-2 border-dashed border-pen bg-black/80">
      <p className="text-lg">Bırak, proje klasörüne kopyalansın</p>
    </div>
  );
}

/** Appears only when opening an image takes noticeably long. */
export function Opening() {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setSlow(true), 300);
    return () => clearTimeout(t);
  }, []);
  if (!slow) return null;
  return <p className="pointer-events-none absolute bottom-3 left-3 rounded-md border border-line bg-surface px-2.5 py-1 text-[13px]">Görsel açılıyor</p>;
}
