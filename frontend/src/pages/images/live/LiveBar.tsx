import { Copy, Square } from "lucide-react";
import { isActive, type LiveState } from "./api";
import { copyPrompt } from "./copyPrompt";

/** Some agents need over a minute for one image. */
const QUIET_AFTER = 150;

export function LiveBar(props: { live: LiveState; onNext: () => void; onStop: () => void; onReview: () => void; onClose: () => void }) {
  const { live } = props;
  const found = live.labelled.length - live.empty;
  const goal = live.limit ? ` / ${Math.min(live.limit, live.labelled.length + live.left)}` : "";
  const quiet = live.phase === "working" && live.author && (live.silent ?? 0) > QUIET_AFTER;
  return (
    <div role="status" className="flex min-h-12 shrink-0 flex-wrap items-center gap-x-3 gap-y-1 border-b border-line bg-surface px-3 py-1.5">
      <span className={`size-2 rounded-full ${isActive(live) ? "bg-pen" : "bg-muted"}`} />
      <p className="min-w-0 flex-1">
        {message(live)}
        {quiet && <span className="text-flag"> {live.silent} sn'dir yanıt yok, ajanın penceresine bak.</span>}
      </p>
      {isActive(live) ? (
        <>
          {live.author && (
            <span className="text-muted">
              {live.labelled.length}
              {goal} görsel
            </span>
          )}
          {!live.author && (
            <button className="btn btn-main" onClick={copyPrompt}>
              <Copy size={16} /> Ajana verilecek metni kopyala
            </button>
          )}
          <button className="btn" onClick={props.onStop}>
            <Square size={14} /> Durdur
          </button>
          {live.phase === "review" && (
            <button className="btn btn-main" onClick={props.onNext}>
              Doğru, sıradaki <kbd>Enter</kbd>
            </button>
          )}
        </>
      ) : (
        <>
          <button className="btn" onClick={props.onClose}>
            Kapat
          </button>
          {found > 0 && live.mode === "auto" && (
            <button className="btn btn-main" onClick={props.onReview}>
              Kontrole başla
            </button>
          )}
        </>
      )}
    </div>
  );
}

function message(s: LiveState): string {
  if (!isActive(s)) {
    const head = s.phase === "stopped" ? "Durduruldu" : "Bitti";
    const none = s.empty ? ` ${s.empty} görselde nesne bulamadı.` : "";
    return `${head}: ${s.labelled.length} görsele bakıldı.${none}`;
  }
  if (!s.author) return "Ajan bekleniyor. Metni kopyalayıp kullandığın ajana yapıştır, bağlanması bir dakikayı bulabilir.";
  if (s.phase === "review") return s.placed
      ? `${s.author} ${s.last} görseline ${s.placed} kutu koydu. Kontrol et, gerekirse düzelt.`
      : `${s.author} ${s.last} görselinde nesne bulamadı. Varsa sen çiz.`;
  return s.current ? `${s.author} bakıyor: ${s.current}` : `${s.author} sıradakine geçiyor`;
}
