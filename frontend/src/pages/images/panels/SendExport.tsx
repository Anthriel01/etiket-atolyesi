import { useCallback, useEffect, useState } from "react";
import { Check, CloudUpload } from "lucide-react";
import { http, url } from "@/lib/api";
import { useTransfer } from "@/lib/transfer";
import { useAsync } from "@/lib/useAsync";
import { PathPicker } from "@/ui/PathPicker";
import { TransferStatus } from "@/ui/TransferStatus";

const REMEMBERED = "etiket.gonder.hedef";

/** Sends one finished export to Google Drive or any other folder. The copy here stays. */
export function SendExport({ projectId, folder, title }: { projectId: string; folder: string; title: string }) {
  const [goal, setGoal] = useState(() => localStorage.getItem(REMEMBERED) ?? "");
  const [packed, setPacked] = useState(true);
  const [choosing, setChoosing] = useState(false);
  const { data: drives } = useAsync(useCallback((s: AbortSignal) => http.get<string[]>(url("/fs/drives"), s), []));
  const { job, error, running, start, cancel } = useTransfer();

  useEffect(() => {
    if (!goal && drives?.[0]) setGoal(`${drives[0]}${drives[0].includes("\\") ? "\\" : "/"}Etiket Atölyesi`);
  }, [goal, drives]);

  const send = () => {
    localStorage.setItem(REMEMBERED, goal);
    void start("send", { project_id: projectId, folder, destination: goal, packed });
  };

  return (
    <div className="rounded-md border border-line p-3">
      <p className="font-semibold">“{title}” çıktısını gönder</p>
      {drives?.length === 0 && (
        <p className="mt-1 text-[14px] text-muted">
          Google Drive bu bilgisayarda görünmüyor. Masaüstü için Google Drive uygulaması açıksa burada kendiliğinden çıkar. Şimdilik başka
          bir klasör seçebilirsin.
        </p>
      )}
      <div className="mt-2 flex items-center gap-2">
        <span className="min-w-0 flex-1 truncate text-[14px]" title={goal}>
          {goal || "Hedef seçilmedi"}
        </span>
        <button type="button" className="btn h-8" onClick={() => setChoosing(!choosing)}>
          {choosing ? "Bitti" : "Klasör seç"}
        </button>
      </div>
      {choosing && (
        <div className="mt-2">
          <PathPicker value={goal} onChange={setGoal} />
        </div>
      )}
      <label className="mt-2 flex cursor-pointer items-start gap-2">
        <input type="checkbox" className="mt-1 accent-pen" checked={packed} onChange={(e) => setPacked(e.target.checked)} />
        <span>
          Tek zip dosyası olarak
          <span className="block text-[14px] text-muted">Yüzlerce küçük dosyadan çok daha hızlı yüklenir, Colab'da da daha hızlı açılır.</span>
        </span>
      </label>
      <button type="button" className="btn mt-3" disabled={!goal || running} onClick={send}>
        <CloudUpload size={16} /> {running ? "Gönderiliyor" : "Gönder"}
      </button>
      <TransferStatus job={job} error={error} onCancel={cancel} />
      {job?.state === "done" && (
        <p role="status" className="mt-2 text-done">
          <Check size={16} className="mr-1 inline" />
          Kopyalandı: <span className="break-all">{job.path}</span>
          {drives?.some((d) => job.path.startsWith(d)) && (
            <span className="block text-[14px] text-muted">Drive buluta arka planda yükler. Bitene kadar bilgisayarı kapatma.</span>
          )}
        </p>
      )}
    </div>
  );
}
