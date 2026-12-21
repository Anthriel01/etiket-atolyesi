import { Copy } from "lucide-react";
import { useCallback, useState, type ReactNode } from "react";
import { toast } from "sonner";
import { errorText } from "@/lib/api";
import { Dialog } from "@/ui/Dialog";
import { useAsync } from "@/lib/useAsync";
import { imagesApi, type ExportFormat, type ExportResult, type SplitBy } from "../data/api";
import type { LabelStore } from "../data/LabelStore";

const FORMATS: { id: ExportFormat; name: string; about: string }[] = [
  { id: "yolo", name: "YOLO", about: "Her görsel için bir .txt dosyası. Ultralytics ile eğitim için." },
  { id: "coco", name: "COCO", about: "Etiketler tek .json dosyasında, ayırırsan eğitim ve doğrulama için birer tane. Detectron2, MMDetection için." },
];

export function ExportDialog(props: { projectId: string; store: LabelStore; remaining: number; onClose: () => void }) {
  const [format, setFormat] = useState<ExportFormat>("yolo");
  const [busy, setBusy] = useState(false);
  const { projectId } = props;
  const videos = useAsync(useCallback((s: AbortSignal) => imagesApi.videos(projectId, s), [projectId])).data?.filter((v) => v.usable);
  const several = (videos?.length ?? 0) > 1;
  const [picked, setSplit] = useState<SplitBy | null>(null);
  const split = picked ?? (several ? "video" : "none");
  const [share, setShare] = useState(20);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ExportResult | null>(null);

  const run = async () => {
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const stuck = await props.store.flushAll();
      if (stuck.length) setError(`${stuck.length} görselin son değişiklikleri kaydedilemedi. Önce onu çöz, sonra dışa aktar.`);
      else setResult(await imagesApi.export(projectId, format, split, share / 100));
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog
      title="Dışa aktar"
      onClose={props.onClose}
      footer={
        <button className="btn btn-main" disabled={busy} onClick={run}>
          {busy ? "Aktarılıyor" : "Dışa aktar"}
        </button>
      }
    >
      <fieldset className="flex flex-col gap-2">
        <legend className="sr-only">Biçim</legend>
        {FORMATS.map((f) => (
          <label key={f.id} className="flex cursor-pointer items-start gap-3 rounded-md border border-line p-3 has-checked:border-pen">
            <input type="radio" name="format" className="mt-1 accent-pen" checked={format === f.id} onChange={() => setFormat(f.id)} />
            <span>
              <b className="block">{f.name}</b>
              <span className="text-[14px] text-muted">{f.about}</span>
            </span>
          </label>
        ))}
      </fieldset>
      <fieldset className="mt-4">
        <legend className="font-semibold">Doğrulama ayrımı</legend>
        <p className="mb-1 text-[14px] text-muted">
          Model, eğitimde görmediği karelerle ölçülür. Aynı videonun kareleri iki tarafa dağılırsa başarı olduğundan yüksek çıkar.
        </p>
        <Split on={split === "video"} disabled={!several} onPick={() => setSplit("video")} title="Videoya göre ayır">
          {several
            ? `${videos!.length} video bulundu: ${videos!.slice(0, 4).map((v) => `${v.video || "adsız"} (${v.usable})`).join(", ")}${videos!.length > 4 ? "…" : ""}`
            : "Etiketli görseller tek videodan görünüyor, en az iki video gerekir."}
        </Split>
        <Split on={split === "mixed"} onPick={() => setSplit("mixed")} title="Karışık ayır">
          Yalnız birbirinden bağımsız çekilmiş fotoğraflar için.
        </Split>
        <Split on={split === "none"} onPick={() => setSplit("none")} title="Ayırma">
          Hepsi eğitime gider.
        </Split>
        {split !== "none" && (
          <label className="mt-2 flex items-center gap-2">
            Doğrulama payı
            <input type="range" min={5} max={50} step={5} className="accent-pen" value={share} onChange={(e) => setShare(Number(e.target.value))} />%{share}
          </label>
        )}
      </fieldset>
      {props.remaining > 0 && <p className="mt-3 text-[14px] text-muted">{props.remaining} görsel henüz tamam işaretli değil.</p>}
      {error && <p role="alert" className="mt-3 text-flag">{error}</p>}
      {result && (
        <div role="status" className="mt-3">
          <p className="text-done">
            {result.images} görsel aktarıldı{result.val > 0 && `: ${result.images - result.val} eğitim, ${result.val} doğrulama`}.
          </p>
          {result.notes.map((n) => (
            <p key={n} className="text-pen">
              {n}
            </p>
          ))}
          <div className="mt-1 flex items-center gap-2">
            <code className="field flex items-center overflow-x-auto font-sans whitespace-nowrap">{result.folder}</code>
            <button
              className="btn btn-icon"
              aria-label="Klasör yolunu kopyala"
              onClick={() => navigator.clipboard.writeText(result.folder).then(() => toast("Yol kopyalandı."), () => toast.error("Kopyalanamadı."))}
            >
              <Copy size={16} />
            </button>
          </div>
        </div>
      )}
    </Dialog>
  );
}

function Split(props: { on: boolean; disabled?: boolean; onPick: () => void; title: string; children: ReactNode }) {
  return (
    <label className={`flex items-start gap-3 py-1.5 ${props.disabled ? "opacity-50" : "cursor-pointer"}`}>
      <input type="radio" name="split" className="mt-1 accent-pen" disabled={props.disabled} checked={props.on} onChange={props.onPick} />
      <span className="min-w-0">
        {props.title}
        <span className="block text-[14px] text-muted">{props.children}</span>
      </span>
    </label>
  );
}
