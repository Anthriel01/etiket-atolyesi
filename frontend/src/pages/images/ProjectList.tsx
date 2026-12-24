import { FolderPlus, X } from "lucide-react";
import { useCallback, useState } from "react";
import { toast } from "sonner";
import { errorText } from "@/lib/api";
import { go } from "@/lib/route";
import { useAsync } from "@/lib/useAsync";
import { Dialog } from "@/ui/Dialog";
import { PathPicker } from "@/ui/PathPicker";
import { Progress } from "@/ui/Progress";
import { imagesApi } from "./data/api";
import type { Project } from "./model/types";

export function ProjectList() {
  const load = useCallback((s: AbortSignal) => imagesApi.projects(s), []);
  const { data, error, reload } = useAsync(load);
  const [adding, setAdding] = useState(false);

  const remove = async (p: Project) => {
    try {
      await imagesApi.removeProject(p.id);
      reload();
      toast(`${p.label} listeden çıkarıldı. Klasörün ve etiketlerin duruyor.`, {
        action: {
          label: "Geri al",
          onClick: () => void imagesApi.createProject(p.path, p.label).then(reload, (e) => toast.error(errorText(e))),
        },
      });
    } catch (e) {
      toast.error(errorText(e));
    }
  };

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-3xl px-6 py-10">
        <header className="mb-6 flex items-center justify-between gap-4">
          <h1 className="text-2xl font-semibold">Görsel etiketleme</h1>
          {!!data?.length && (
            <button className="btn btn-main" onClick={() => setAdding(true)}>
              <FolderPlus size={17} /> Klasör ekle
            </button>
          )}
        </header>
        {error && (
          <p role="alert" className="mb-4 flex items-center gap-3 text-flag">
            {error}
            <button className="btn text-text" onClick={reload}>
              Yeniden dene
            </button>
          </p>
        )}
        {data?.length === 0 && (
          <div className="border-t border-line pt-6">
            <p className="max-w-prose">
              Fotoğraflarının durduğu klasörü seç. Etiketler o klasörün içindeki <b>.etiket</b> klasöründe saklanır, fotoğraflara dokunulmaz.
            </p>
            <button className="btn btn-main mt-4" onClick={() => setAdding(true)}>
              <FolderPlus size={17} /> Klasör ekle
            </button>
          </div>
        )}
        <ul>
          {data?.map((p) => (
            <li key={p.id} className="group flex items-center gap-2 border-t border-line last:border-b">
              <a href={`#/gorsel/${encodeURIComponent(p.id)}`} className="flex min-w-0 flex-1 items-center gap-6 rounded-md px-2 py-3.5 hover:bg-surface">
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-[17px] font-semibold">{p.label}</span>
                  <span className={`block truncate text-[13px] ${p.error ? "text-flag" : "text-muted"}`}>{p.error ?? p.path}</span>
                </span>
                {!p.error && (
                  <span className="w-48 shrink-0">
                    <span className="mb-1.5 flex justify-between text-[13px] text-muted">
                      <span>
                        <span className="text-text">{p.done}</span> / {p.total} tamam
                      </span>
                      <span>{p.boxes} kutu</span>
                    </span>
                    <Progress done={p.done} total={p.total} />
                  </span>
                )}
              </a>
              <button
                className="btn btn-quiet btn-icon opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
                aria-label={`${p.label} projesini listeden çıkar`}
                title="Listeden çıkar (dosyalar silinmez)"
                onClick={() => remove(p)}
              >
                <X size={17} />
              </button>
            </li>
          ))}
        </ul>
      </div>
      {adding && <NewProjectDialog onClose={() => setAdding(false)} />}
    </div>
  );
}

const lastPart = (path: string) => path.split(/[\\/]/).filter(Boolean).pop() ?? "";

function NewProjectDialog({ onClose }: { onClose: () => void }) {
  const [path, setPath] = useState("");
  const [label, setLabel] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const create = async () => {
    setBusy(true);
    setError(null);
    try {
      const project = await imagesApi.createProject(path, label.trim() || lastPart(path));
      go("gorsel", project.id);
    } catch (e) {
      setError(errorText(e));
      setBusy(false);
    }
  };

  return (
    <Dialog
      title="Görsel klasörü ekle"
      onClose={onClose}
      footer={
        <button className="btn btn-main" disabled={!path || busy} onClick={create}>
          Etiketlemeye başla
        </button>
      }
    >
      <PathPicker value={path} onChange={setPath} area="gorsel" />
      <p className="mt-2 text-[13px] text-muted">Olmayan bir klasörün yolunu yazarsan oluşturulur, görselleri sonra sürükleyip bırakabilirsin.</p>
      <label className="mt-4 block">
        <span className="mb-1 block text-[14px]">Proje adı</span>
        <input className="field" placeholder={lastPart(path) || "Klasörün adı kullanılır"} maxLength={80} value={label} onChange={(e) => setLabel(e.target.value)} />
      </label>
      {error && <p role="alert" className="mt-3 text-flag">{error}</p>}
    </Dialog>
  );
}
