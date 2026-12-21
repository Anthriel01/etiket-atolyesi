import { Copy } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { errorText } from "@/lib/api";
import { Dialog } from "@/ui/Dialog";
import { imagesApi, type ExportFormat } from "../data/api";
import type { LabelStore } from "../data/LabelStore";

const FORMATS: { id: ExportFormat; name: string; about: string }[] = [
  { id: "yolo", name: "YOLO", about: "Her görsel için bir .txt dosyası. Ultralytics ile eğitim için." },
  { id: "coco", name: "COCO", about: "Bütün etiketler tek bir .json dosyasında. Detectron2, MMDetection için." },
];

export function ExportDialog(props: { projectId: string; store: LabelStore; remaining: number; onClose: () => void }) {
  const [format, setFormat] = useState<ExportFormat>("yolo");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<{ folder: string; images: number } | null>(null);

  const run = async () => {
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const stuck = await props.store.flushAll();
      if (stuck.length) setError(`${stuck.length} görselin son değişiklikleri kaydedilemedi. Önce onu çöz, sonra dışa aktar.`);
      else setResult(await imagesApi.export(props.projectId, format));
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
      {props.remaining > 0 && <p className="mt-3 text-[14px] text-muted">{props.remaining} görsel henüz tamam işaretli değil.</p>}
      {error && <p role="alert" className="mt-3 text-flag">{error}</p>}
      {result && (
        <div role="status" className="mt-3">
          <p className="text-done">{result.images} görsel aktarıldı.</p>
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
