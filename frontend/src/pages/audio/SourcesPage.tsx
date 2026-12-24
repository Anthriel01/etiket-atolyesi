import { Plus, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { errorText, http, url } from "@/lib/api";
import { go } from "@/lib/route";
import { Dialog } from "@/ui/Dialog";
import { PathPicker } from "@/ui/PathPicker";
import { Progress } from "@/ui/Progress";
import type { Candidate, Source } from "./types";

const FILES = /\.(wav|flac|mp3|ogg|opus|m4a|parquet|tar|tgz|tar\.gz|csv|tsv|jsonl)$/i;
const KINDS: Record<string, string> = { folder: "Klasör", tar: "Arşiv", parquet: "Parquet" };

export function SourcesPage(props: { sources: Source[] | null; error: string | null; onChanged: () => void }) {
  const { sources, error, onChanged } = props;
  const [adding, setAdding] = useState(false);

  const remove = async (s: Source) => {
    if (s.pending && !confirm(`${s.pending} düzeltme henüz dosyaya işlenmedi. Yine de listeden çıkarılsın mı?`)) return;
    try {
      await http.del(url(`/audio/sources/${s.id}`));
      onChanged();
    } catch (e) {
      toast.error(errorText(e));
    }
  };

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-[820px] px-6 py-10">
        <header className="mb-6 flex items-center justify-between">
          <h1 className="text-2xl font-semibold">Ses kaynakları</h1>
          <button className="btn btn-main" onClick={() => setAdding(true)}>
            <Plus size={18} /> Kaynak ekle
          </button>
        </header>
        {error && <p className="text-flag">{error}</p>}
        {sources?.length === 0 && (
          <p className="max-w-[60ch] text-muted">
            Henüz kaynak yok. Ses klasörünü, parquet dosyasını ya da tar.gz arşivini ekle; ses ve transkript yan yana açılır.
          </p>
        )}
        <ul className="divide-y divide-line border-y border-line empty:hidden">
          {sources?.map((s) => (
            <li key={s.id} className="flex items-center gap-2">
              <button
                className="min-w-0 flex-1 rounded-md px-2 py-4 text-left hover:bg-surface disabled:cursor-default"
                disabled={!!s.error}
                onClick={() => go("ses", s.id)}
              >
                <span className="flex items-baseline gap-3">
                  <span className="truncate text-lg">{s.label}</span>
                  <span className="shrink-0 text-[13px] text-muted">{KINDS[s.kind] ?? s.kind}</span>
                  <span className="ml-auto shrink-0 text-muted">
                    {s.done} / {s.total}
                  </span>
                </span>
                <span className="mb-2 block truncate text-[13px] text-muted">{s.path}</span>
                {s.error ? <span className="text-flag">{s.error}</span> : <Progress done={s.done} total={s.total} />}
                {s.pending > 0 && (
                  <span className="mt-2 block text-[13px] text-pen">{s.pending} düzeltme dosyaya işlenmeyi bekliyor</span>
                )}
              </button>
              <button
                className="btn btn-quiet btn-icon"
                onClick={() => remove(s)}
                aria-label={`${s.label} kaynağını listeden çıkar`}
                title="Listeden çıkar (dosyalar silinmez)"
              >
                <X size={16} />
              </button>
            </li>
          ))}
        </ul>
      </div>
      {adding && <AddSource onClose={() => setAdding(false)} />}
    </div>
  );
}

function AddSource({ onClose }: { onClose: () => void }) {
  const [path, setPath] = useState("");
  const [found, setFound] = useState<Candidate[] | null>(null);
  const [busy, setBusy] = useState(false);

  const guard = async (run: () => Promise<void>) => {
    setBusy(true);
    try {
      await run();
    } catch (e) {
      toast.error(errorText(e));
    } finally {
      setBusy(false);
    }
  };
  const probe = () => guard(async () => setFound(await http.post<Candidate[]>(url("/audio/probe"), { path })));
  const add = (c: Candidate) =>
    guard(async () => {
      const { kind, path: at, text_field, label } = c;
      const s = await http.post<Source>(url("/audio/sources"), { kind, path: at, text_field, label });
      go("ses", s.id);
    });

  return (
    <Dialog
      title="Kaynak ekle"
      onClose={onClose}
      footer={
        <button className="btn btn-main" disabled={!path || busy} onClick={probe}>
          {busy ? "Bakılıyor…" : "İçinde ne var?"}
        </button>
      }
    >
      <PathPicker
        value={path}
        files={FILES}
        area="ses"
        onChange={(p) => {
          setPath(p);
          setFound(null);
        }}
      />
      {found && (
        <ul className="mt-4 divide-y divide-line border-y border-line">
          {found.map((c, i) => (
            <li key={`${c.kind}${c.path}`} className="flex items-center gap-3 py-3">
              <span className="min-w-0 flex-1">
                <span className="block truncate">{c.label}</span>
                <span className="text-[13px] text-muted">
                  {KINDS[c.kind] ?? c.kind}, {c.records} kayıt
                </span>
              </span>
              {c.text_fields.length > 1 && (
                <select
                  className="field w-40"
                  aria-label="Metin sütunu"
                  title="Transkriptin bulunduğu sütun"
                  value={c.text_field ?? ""}
                  onChange={(e) => setFound(found.map((x, k) => (k === i ? { ...x, text_field: e.target.value } : x)))}
                >
                  {!c.text_field && <option value="">Metin sütunu seç</option>}
                  {c.text_fields.map((f) => (
                    <option key={f}>{f}</option>
                  ))}
                </select>
              )}
              <button className="btn" disabled={busy || (c.text_fields.length > 0 && !c.text_field)} onClick={() => add(c)}>
                Ekle ve aç
              </button>
            </li>
          ))}
        </ul>
      )}
    </Dialog>
  );
}
