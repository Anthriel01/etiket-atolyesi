import { Check } from "lucide-react";
import { toast } from "sonner";
import { errorText } from "@/lib/api";
import type { Doc, LabelStore } from "../data/LabelStore";

export function SaveStatus({ pending }: { pending: Doc[] }) {
  const stuck = pending.some((d) => d.state === "error" || d.state === "conflict");
  return (
    <span className={`flex w-32 items-center justify-end gap-1.5 text-[13px] ${stuck ? "text-flag" : "text-muted"}`}>
      {stuck ? "Kaydedilemedi" : pending.length ? "Kaydediliyor" : <><Check size={14} /> Kaydedildi</>}
    </span>
  );
}

/** Shown only when a save needs the user. Says what happened and what each choice does. */
export function SaveProblem(props: { pending: Doc[]; shown: string | null; store: LabelStore; onVisit: (name: string) => void }) {
  const { pending, shown, store } = props;
  const stuck = pending.filter((d) => d.state === "conflict" || d.state === "error");
  const doc = stuck.find((d) => d.name === shown) ?? stuck[0];
  if (!doc) return null;
  const elsewhere = doc.name !== shown;
  const settle = (keep: "mine" | "saved") => store.resolve(doc.name, keep).catch((e) => toast.error(errorText(e)));
  return (
    <div role="alert" className="absolute inset-x-3 top-3 z-10 mx-auto flex max-w-2xl flex-wrap items-center gap-2 rounded-md border border-flag bg-surface p-3">
      <p className="min-w-60 flex-1 text-[14px]">
        {doc.state === "conflict" ? (
          <>
            <b>{elsewhere ? doc.name : "Bu görsel"}</b> sen düzenlerken başka bir yerden değişti (başka sekme ya da kabul edilen bir öneri). Senin
            son değişikliklerin henüz kaydedilmedi.
          </>
        ) : (
          <>
            {elsewhere && <b>{doc.name}: </b>}
            {doc.message} Değişikliklerin bu sekmede duruyor, kapatma.
          </>
        )}
      </p>
      {elsewhere && (
        <button className="btn" onClick={() => props.onVisit(doc.name)}>
          Görsele git
        </button>
      )}
      {doc.state === "error" && (
        <button className="btn" onClick={() => store.retry(doc.name)}>
          Yeniden dene
        </button>
      )}
      {doc.state === "conflict" && !elsewhere && (
        <>
          <button className="btn" onClick={() => settle("saved")}>
            Kayıtlı hali aç
          </button>
          <button className="btn btn-main" onClick={() => settle("mine")}>
            Benimkini kaydet
          </button>
        </>
      )}
    </div>
  );
}
