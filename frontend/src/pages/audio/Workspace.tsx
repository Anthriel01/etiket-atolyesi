import { ArrowLeft, Check, ChevronLeft, ChevronRight, Flag, ListChecks, Pause, Play, RefreshCw, Repeat, RotateCcw, RotateCw, Save, Undo2 } from "lucide-react";
import { useCallback, useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { errorText, http, url } from "@/lib/api";
import { useAsync } from "@/lib/useAsync";
import { Progress } from "@/ui/Progress";
import { ScanDialog, type Finding } from "@/ui/ScanDialog";
import { RecordList } from "./RecordList";
import { clockText, timeline } from "./timing";
import { TranscriptEditor } from "./TranscriptEditor";
import type { AudioRecord, Peaks, Source, Status } from "./types";
import { usePlayer, type Player } from "./usePlayer";
import { useRecord, type SaveState } from "./useRecord";
import { useRecords } from "./useRecords";
import { Waveform } from "./Waveform";

const SPEEDS = [0.75, 1, 1.25, 1.5, 2];
const SKIP = 2;
const LOOP = 3;

type Place = { key: string; index: number };
const placeOf = (id: string): Place | null => JSON.parse(localStorage.getItem(`ses.yer.${id}`) ?? "null");

export function Workspace({ source, onSource }: { source: Source; onSource: (s: Source) => void }) {
  const [place] = useState(() => placeOf(source.id));
  const [key, setKey] = useState<string | null>(place?.key ?? null);
  const [status, setStatus] = useState<Status | "">("");
  const [query, setQuery] = useState("");
  const q = useDeferredValue(query.trim());
  const [follow, setFollow] = useState(() => localStorage.getItem("ses.devam") !== "0");
  const [applying, setApplying] = useState(false);
  const [scanning, setScanning] = useState(false);
  const field = useRef<HTMLTextAreaElement>(null);

  const list = useRecords(source.id, status, q, place?.index ?? 0);
  const { items, patch } = list;

  const refreshSource = useCallback(async () => {
    const all = await http.get<Source[]>(url("/audio/sources"));
    const mine = all.find((s) => s.id === source.id);
    if (mine) onSource(mine);
  }, [source.id, onSource]);

  const onSaved = useCallback(
    (r: AudioRecord) => {
      patch(r);
      refreshSource().catch(() => undefined);
    },
    [patch, refreshSource],
  );
  const { record, draft, state, error, edit, save, revert, refresh } = useRecord(source.id, key, onSaved);

  useEffect(() => {
    if (key === null && items?.length) setKey((items.find((i) => i.status === "open") ?? items[0]).key);
  }, [key, items]);

  useEffect(() => {
    if (record) localStorage.setItem(`ses.yer.${source.id}`, JSON.stringify({ key: record.key, index: record.index }));
  }, [record, source.id]);

  // A jump from the scan can land outside the loaded part of the list.
  const centered = useRef<string | null>(null);
  const { center } = list;
  useEffect(() => {
    if (!record || !items || status || q || centered.current === record.key) return;
    if (record.key !== key || items.some((i) => i.key === record.key)) return;
    centered.current = record.key;
    center(record.index);
  }, [record, items, status, q, key, center]);

  const shownKey = record?.key ?? null;
  const media = (what: string) => (shownKey === null ? null : url(`/audio/sources/${source.id}/${what}`, { key: shownKey }));
  const player = usePlayer(media("audio"), follow);
  const loadPeaks = useCallback(
    (s: AbortSignal) =>
      shownKey === null
        ? new Promise<Peaks>(() => undefined)
        : http.get<Peaks>(url(`/audio/sources/${source.id}/peaks`, { key: shownKey }), s).then((p) => ({ ...p, key: shownKey })),
    [source.id, shownKey],
  );
  const loaded = useAsync<Peaks & { key?: string }>(loadPeaks).data;
  const peaks = loaded?.key === shownKey ? loaded : null;
  const tokens = useMemo(() => timeline(draft, record?.words ?? [], peaks), [draft, record?.words, peaks]);

  const at = items?.findIndex((i) => i.key === key) ?? -1;
  const { grow } = list;
  useEffect(() => {
    if (items && at >= items.length - 3) grow(true);
  }, [at, items, grow]);

  const move = useCallback(
    async (by: number, mark?: Status) => {
      if (!(await save(mark))) return;
      const next = items?.[at + by];
      if (next) setKey(next.key);
      else if (mark) toast.success("Listenin sonuna geldin.");
    },
    [save, items, at],
  );

  const select = useCallback(
    async (k: string) => {
      if (await save()) setKey(k);
    },
    [save],
  );

  const flag = useCallback(() => save(record?.status === "flagged" ? "open" : "flagged"), [save, record?.status]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (document.querySelector("dialog[open]")) return;
      const typing = e.target instanceof HTMLElement && /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName);
      const ctrl = e.ctrlKey || e.metaKey;
      const act = (run: () => unknown) => {
        e.preventDefault();
        run();
      };
      if (e.code === "Space" && (ctrl || !typing)) return act(player.toggle);
      if (ctrl && e.key === "Enter") return act(() => !e.repeat && move(1, "done"));
      if (ctrl && e.code === "KeyS") return act(() => save());
      if (e.key === "Escape" && player.loop) return act(() => player.setLoop(null));
      if (e.key === "Escape" && typing) return act(() => (e.target as HTMLElement).blur());
      if (!e.altKey || ctrl) return;
      if (e.key === "ArrowLeft") return act(() => player.skip(-SKIP));
      if (e.key === "ArrowRight") return act(() => player.skip(SKIP));
      if (e.key === "ArrowUp") return act(() => move(-1));
      if (e.key === "ArrowDown") return act(() => move(1));
      if (e.code === "KeyL") return act(() => !e.repeat && player.loopLast(LOOP));
      if (e.code === "KeyX") return act(() => !e.repeat && flag());
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [player, move, save, flag]);

  const apply = async () => {
    setApplying(true);
    try {
      if (!(await save())) return;
      const { applied } = await http.post<{ applied: number }>(url(`/audio/sources/${source.id}/apply`));
      toast.success(`${applied} düzeltme dosyaya yazıldı.`);
      list.reload();
      await Promise.all([refresh(), refreshSource()]);
    } catch (e) {
      toast.error(errorText(e), { duration: 10000 });
    } finally {
      setApplying(false);
    }
  };

  const reload = async () => {
    try {
      await save();
      onSource(await http.post<Source>(url(`/audio/sources/${source.id}/reload`)));
      list.reload();
      await refresh();
    } catch (e) {
      toast.error(errorText(e));
    }
  };

  return (
    <div className="flex h-full flex-col">
      <header className="flex h-14 shrink-0 items-center gap-3 border-b border-line px-3">
        <a href="#/ses" className="btn btn-quiet btn-icon" aria-label="Kaynaklara dön">
          <ArrowLeft size={18} />
        </a>
        <h1 className="min-w-0 truncate text-lg font-semibold" title={source.path}>
          {source.label}
        </h1>
        <div className="ml-auto w-44 shrink-0">
          <div className="mb-1 text-right text-[13px] text-muted">
            {source.done} / {source.total} tamam
          </div>
          <Progress done={source.done} total={source.total} />
        </div>
        <button
          className="btn btn-quiet btn-icon"
          onClick={() => void save().then(() => setScanning(true))}
          aria-label="Hata taraması"
          title="Hata taraması: boş, takılan ya da süresiyle uyuşmayan metinler"
        >
          <ListChecks size={18} />
        </button>
        <button className="btn btn-quiet btn-icon" onClick={reload} aria-label="Dosyayı yeniden oku" title="Dosyayı yeniden oku">
          <RefreshCw size={16} />
        </button>
        {(!source.instant || source.pending > 0) && (
          <button className="btn" disabled={!source.pending || applying} onClick={apply}>
            <Save size={16} />
            {applying ? "Yazılıyor…" : `Dosyaya işle (${source.pending})`}
          </button>
        )}
      </header>

      <div className="flex min-h-0 flex-1">
        <RecordList
          items={items}
          total={list.total}
          hasBefore={list.start > 0}
          loads={list.loads}
          error={list.error}
          selected={key}
          status={status}
          query={query}
          onStatus={setStatus}
          onQuery={setQuery}
          onSelect={select}
          onGrow={grow}
        />
        <section className="flex min-w-0 flex-1 flex-col" aria-label="Kayıt">
          <div className="border-b border-line px-6 pt-4 pb-3">
            <Waveform data={peaks} player={player} />
            <Controls
              player={player}
              duration={peaks?.duration ?? record?.duration ?? 0}
              follow={follow}
              onFollow={(v) => {
                localStorage.setItem("ses.devam", v ? "1" : "0");
                setFollow(v);
              }}
            />
          </div>

          <div
            className="min-h-0 flex-1 cursor-text overflow-y-auto px-6 py-6"
            onClick={(e) => e.target === e.currentTarget && field.current?.focus()}
          >
            <div className="mx-auto max-w-[820px]">
              {error ? (
                <p className="text-flag">{error}</p>
              ) : (
                record && (
                  <>
                    <TranscriptEditor
                      key={record.key}
                      field={field}
                      text={draft}
                      tokens={tokens}
                      player={player}
                      onChange={edit}
                      onBlur={() => save()}
                    />
                    {record.pending && record.file_text !== draft && (
                      <div className="mt-6 border-t border-line pt-3 text-muted">
                        <div className="flex items-center justify-between text-[13px]">
                          Dosyadaki metin
                          <button className="btn btn-quiet h-7 px-2" onClick={revert}>
                            <Undo2 size={14} /> Buna dön
                          </button>
                        </div>
                        <p className="mt-1 whitespace-pre-wrap">{record.file_text || "(boş)"}</p>
                      </div>
                    )}
                  </>
                )
              )}
            </div>
          </div>

          <footer className="flex flex-wrap items-center gap-2 border-t border-line px-6 py-3">
            <button className="btn btn-icon" disabled={at <= 0} onClick={() => move(-1)} aria-label="Önceki kayıt" title="Önceki (Alt+↑)">
              <ChevronLeft size={18} />
            </button>
            <button
              className="btn btn-icon"
              disabled={!items || at >= items.length - 1}
              onClick={() => move(1)}
              aria-label="Sonraki kayıt"
              title="Sonraki (Alt+↓)"
            >
              <ChevronRight size={18} />
            </button>
            <button
              className={`btn ${record?.status === "flagged" ? "border-flag text-flag" : ""}`}
              aria-pressed={record?.status === "flagged"}
              disabled={!record}
              onClick={flag}
            >
              <Flag size={16} /> Sorunlu <kbd>Alt X</kbd>
            </button>
            <Saved state={state} record={record} />
            <button className="btn btn-main ml-auto" disabled={!record} onClick={() => move(1, "done")}>
              <Check size={18} /> Tamam, sonraki <kbd>Ctrl Enter</kbd>
            </button>
          </footer>
        </section>
      </div>
      {scanning && (
        <ScanDialog
          load={(s) => http.get<Finding[]>(url(`/audio/sources/${source.id}/checks`), s)}
          clean="Sorun bulunmadı."
          onPick={(k) => {
            setScanning(false);
            setStatus("");
            setQuery("");
            centered.current = null;
            void select(k);
          }}
          onClose={() => setScanning(false)}
        />
      )}
    </div>
  );
}

function Controls(props: { player: Player; duration: number; follow: boolean; onFollow: (v: boolean) => void }) {
  const { player, duration } = props;
  const time = useRef<HTMLSpanElement>(null);
  useEffect(
    () =>
      player.subscribe((t) => {
        if (time.current) time.current.textContent = clockText(t);
      }),
    [player],
  );
  return (
    <div className="mt-3 flex flex-wrap items-center gap-2">
      <button className="btn btn-icon" onClick={() => player.skip(-SKIP)} aria-label="2 saniye geri" title="2 sn geri (Alt+←)">
        <RotateCcw size={16} />
      </button>
      <button className="btn w-28" onClick={player.toggle} title="Ctrl+Boşluk, metin dışında Boşluk">
        {player.playing ? <Pause size={18} /> : <Play size={18} />}
        {player.playing ? "Durdur" : "Oynat"}
      </button>
      <button className="btn btn-icon" onClick={() => player.skip(SKIP)} aria-label="2 saniye ileri" title="2 sn ileri (Alt+→)">
        <RotateCw size={16} />
      </button>
      <button
        className={`btn ${player.loop ? "border-pen text-pen" : "btn-icon"}`}
        aria-pressed={player.loop !== null}
        onClick={() => player.loopLast(LOOP)}
        title={player.loop ? "Döngüyü kapat (Esc)" : `Son ${LOOP} saniyeyi döngüde çal (Alt+L). Dalga formunda sürükleyerek de bölge seçebilirsin.`}
      >
        <Repeat size={16} />
        {player.loop && `${(player.loop.to - player.loop.from).toFixed(1).replace(".", ",")} sn döngüde`}
      </button>
      <span className="ml-2 text-muted">
        <span ref={time} className="text-text">
          0:00
        </span>{" "}
        / {clockText(duration)}
      </span>
      <label className="ml-auto flex cursor-pointer items-center gap-2 text-[13px] text-muted">
        <input type="checkbox" className="accent-pen" checked={props.follow} onChange={(e) => props.onFollow(e.target.checked)} />
        Sonrakini kendiliğinden çal
      </label>
      <div className="flex rounded-md border border-line" role="group" aria-label="Hız">
        {SPEEDS.map((s) => (
          <button
            key={s}
            aria-pressed={player.speed === s}
            className="h-[34px] px-2 text-[13px] text-muted hover:text-text aria-pressed:bg-raised aria-pressed:text-text"
            onClick={() => player.setSpeed(s)}
          >
            {String(s).replace(".", ",")}×
          </button>
        ))}
      </div>
    </div>
  );
}

function Saved({ state, record }: { state: SaveState; record: AudioRecord | null }) {
  if (!record) return null;
  const text =
    state === "failed"
      ? "Kaydedilemedi"
      : state !== "clean"
        ? "Kaydediliyor…"
        : record.pending
          ? "Kaydedildi, dosyaya işlenmeyi bekliyor"
          : "Dosyayla aynı";
  return (
    <span role="status" className={`ml-2 text-[13px] ${state === "failed" ? "text-flag" : "text-muted"}`}>
      {text}
      {!record.words.length && record.text && " · vurgu yaklaşık"}
    </span>
  );
}
