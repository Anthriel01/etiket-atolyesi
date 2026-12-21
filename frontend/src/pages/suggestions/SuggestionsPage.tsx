import { Check, X } from "lucide-react";
import { useCallback, useState } from "react";
import { toast } from "sonner";
import { errorText, http, url } from "@/lib/api";
import { useAsync } from "@/lib/useAsync";
import { diffWords } from "./diff";

type Suggestion = {
  id: number;
  kind: "transcript" | "boxes";
  target_id: string;
  key: string;
  payload: { text?: string; base?: string; boxes?: { group: string }[] };
  author: string;
  note: string;
};

export function SuggestionsPage() {
  const load = useCallback((s: AbortSignal) => http.get<Suggestion[]>(url("/suggestions"), s), []);
  const { data, error, reload } = useAsync(load);
  const [busy, setBusy] = useState<number | null>(null);

  const answer = async (s: Suggestion, verdict: "accept" | "reject") => {
    setBusy(s.id);
    try {
      await http.post(url(`/suggestions/${s.id}/${verdict}`));
    } catch (e) {
      toast.error(errorText(e));
    } finally {
      setBusy(null);
      reload();
    }
  };

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-[820px] px-6 py-10">
        <h1 className="mb-6 text-2xl font-semibold">Öneriler</h1>
        {error && <p className="text-flag">{error}</p>}
        {data?.length === 0 && (
          <p className="max-w-[60ch] text-muted">
            Bekleyen öneri yok. Bağladığın yapay zeka ajanlarının düzeltmeleri burada birikir, sen onaylamadan hiçbir dosya değişmez.
          </p>
        )}
        <ul className="divide-y divide-line border-y border-line empty:hidden">
          {data?.map((s) => (
            <li key={s.id} className="py-4">
              <div className="flex items-center gap-2 text-[13px] text-muted">
                <span className="text-text">{s.author}</span>
                <a
                  className="min-w-0 truncate underline decoration-line underline-offset-4 hover:text-text"
                  href={s.kind === "boxes" ? `#/gorsel/${s.target_id}/${encodeURIComponent(s.key)}` : `#/ses/${s.target_id}`}
                >
                  {s.key}
                </a>
                <span className="ml-auto flex shrink-0 gap-2">
                  <button className="btn" disabled={busy !== null} onClick={() => answer(s, "reject")}>
                    <X size={16} /> Reddet
                  </button>
                  <button className="btn" disabled={busy !== null} onClick={() => answer(s, "accept")}>
                    <Check size={16} className="text-done" /> Kabul et
                  </button>
                </span>
              </div>
              {s.kind === "transcript" ? (
                <p className="mt-2 text-lg leading-relaxed break-words">
                  {diffWords(s.payload.base ?? "", s.payload.text ?? "").map((p, i) =>
                    p.kind === "same" ? (
                      <span key={i}>{p.text}</span>
                    ) : p.kind === "gone" ? (
                      <del key={i} className="text-flag">
                        {p.text}
                      </del>
                    ) : (
                      <ins key={i} className="bg-done/20 text-done no-underline">
                        {p.text}
                      </ins>
                    ),
                  )}
                </p>
              ) : (
                <p className="mt-2">Eklenecek kutular: {s.payload.boxes?.map((b) => b.group).join(", ")}</p>
              )}
              {s.note && <p className="mt-1 text-muted">{s.note}</p>}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
