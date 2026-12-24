import { CloudUpload, Copy } from "lucide-react";
import { useCallback, useState, type ReactNode } from "react";
import { toast } from "sonner";
import { errorText } from "@/lib/api";
import { Dialog } from "@/ui/Dialog";
import { useAsync } from "@/lib/useAsync";
import { imagesApi, type ExportFormat, type ExportResult, type SplitBy } from "../data/api";
import type { LabelStore } from "../data/LabelStore";
import { megabytes } from "@/lib/transfer";
import { SendExport } from "./SendExport";

const FORMATS: { id: ExportFormat; name: string; about: string }[] = [
  { id: "yolo", name: "YOLO", about: "Her görsel için bir .txt dosyası. Ultralytics ile eğitim için." },
  { id: "coco", name: "COCO", about: "Etiketler tek .json dosyasında, ayırırsan eğitim ve doğrulama için birer tane. Detectron2, MMDetection için." },
];

export function ExportDialog(props: { projectId: string; store: LabelStore; remaining: number; onClose: () => void }) {
  const [format, setFormat] = useState<ExportFormat>("yolo");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const { projectId } = props;
  const videos = useAsync(useCallback((s: AbortSignal) => imagesApi.videos(projectId, s), [projectId])).data?.filter((v) => v.usable);
  const past = useAsync(useCallback((s: AbortSignal) => imagesApi.exports(projectId, s), [projectId]));
  const wanted = name.trim().toLocaleLowerCase("tr");
  const taken = wanted !== "" && past.data?.some((e) => e.format === format && e.name.toLocaleLowerCase("tr") === wanted);
  const several = (videos?.length ?? 0) > 1;
  const [picked, setSplit] = useState<SplitBy | null>(null);
  const split = picked ?? (several ? "video" : "none");
  const [share, setShare] = useState(20);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ExportResult | null>(null);
  const [sending, setSending] = useState<string | null>(null);

  const run = async () => {
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const stuck = await props.store.flushAll();
      if (stuck.length) setError(`${stuck.length} görselin son değişiklikleri kaydedilemedi. Önce onu çöz, sonra dışa aktar.`);
      else setResult(await imagesApi.export(projectId, format, name.trim(), split, share / 100));
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
      past.reload();
    }
  };

  return (
    <Dialog
      title="Dışa aktar"
      onClose={props.onClose}
      footer={
        <button className="btn btn-main" disabled={busy || !wanted || taken} onClick={run}>
          {busy ? "Aktarılıyor" : "Dışa aktar"}
        </button>
      }
    >
      <label className="mb-4 block">
        <span className="font-semibold">İsim</span>
        <input
          className="field mt-1"
          data-autofocus
          maxLength={80}
          placeholder="ör. drone-seti-1"
          value={name}
          onChange={(e) => {
            setName(e.target.value);
            setResult(null);
            setError(null);
          }}
          onKeyDown={(e) => e.key === "Enter" && !busy && wanted && !taken && void run()}
        />
        <span className={`mt-1 block text-[14px] ${taken && !result ? "text-flag" : "text-muted"}`}>
          {taken && !result
            ? "Bu isimde bir çıktı var. Eskisi silinmesin diye başka bir isim ver."
            : "Bu isimle ayrı bir klasör açılır, önceki çıktılara dokunulmaz."}
        </span>
      </label>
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
          <p className="text-[14px] text-muted">
            Görseller diskte {megabytes(result.extra_bytes)} ek yer kapladı. Windows ortak dosyaları iki kez saydığı için klasör daha büyük görünebilir.
          </p>
          <div className="mt-1 flex items-center gap-2">
            <code className="field flex items-center overflow-x-auto font-sans whitespace-nowrap">{result.folder}</code>
            <CopyPath path={result.folder} />
          </div>
          <div className="mt-3">
            <SendExport key={result.folder} projectId={projectId} folder={result.folder} title={name.trim()} />
          </div>
        </div>
      )}
      {!!past.data?.length && (
        <section className="mt-5 border-t border-line pt-3">
          <h3 className="font-semibold">Önceki çıktılar</h3>
          <ul>
            {past.data.map((e) => (
              <li key={e.folder}>
                <div className="flex items-center gap-3">
                <span className="min-w-0 flex-1 truncate" title={e.folder}>
                  {e.name || "isimsiz"}
                </span>
                <span className="shrink-0 text-[14px] text-muted">
                  {e.format.toUpperCase()}, {e.images} görsel, {new Date(e.made * 1000).toLocaleDateString("tr")}
                </span>
                <CopyPath path={e.folder} />
                {e.folder !== result?.folder && (
                  <button
                    className="btn btn-quiet btn-icon"
                    aria-label={`${e.name || "isimsiz"} çıktısını gönder`}
                    title="Drive'a ya da başka klasöre gönder"
                    aria-expanded={sending === e.folder}
                    onClick={() => setSending(sending === e.folder ? null : e.folder)}
                  >
                    <CloudUpload size={16} />
                  </button>
                )}
                </div>
                {sending === e.folder && e.folder !== result?.folder && (
                  <SendExport projectId={projectId} folder={e.folder} title={e.name || "isimsiz"} />
                )}
              </li>
            ))}
          </ul>
        </section>
      )}
    </Dialog>
  );
}

function CopyPath({ path }: { path: string }) {
  return (
    <button
      className="btn btn-quiet btn-icon"
      aria-label="Klasör yolunu kopyala"
      title="Klasör yolunu kopyala"
      onClick={() => navigator.clipboard.writeText(path).then(() => toast("Yol kopyalandı."), () => toast.error("Kopyalanamadı."))}
    >
      <Copy size={16} />
    </button>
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
