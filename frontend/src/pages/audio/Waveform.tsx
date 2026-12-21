import { useCallback, useEffect, useRef, useState, type PointerEvent } from "react";
import type { Peaks } from "./types";
import type { Player } from "./usePlayer";

/** Longer clips are shown one page at a time, with a thin map of the whole clip above. */
const PAGE = 60;
const BAR = 3;

export function Waveform({ data, player }: { data: Peaks | null; player: Player }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const needle = useRef<HTMLDivElement>(null);
  const mapNeedle = useRef<HTMLDivElement>(null);
  const [page, setPage] = useState(0);
  const [width, setWidth] = useState(0);
  const duration = data?.duration ?? 0;
  const long = duration > PAGE * 1.25;
  const from = long ? page * PAGE : 0;
  const span = long ? Math.min(PAGE, duration - from) || PAGE : duration;

  useEffect(() => {
    const el = canvas.current!;
    const watch = new ResizeObserver(() => setWidth(el.clientWidth));
    watch.observe(el);
    return () => watch.disconnect();
  }, []);

  useEffect(
    () =>
      player.subscribe((time) => {
        if (long) setPage(Math.floor(Math.min(time, duration - 0.01) / PAGE));
        const at = span ? Math.min(1, Math.max(0, (time - from) / span)) : 0;
        if (needle.current) needle.current.style.transform = `translateX(${at * width}px)`;
        if (mapNeedle.current) mapNeedle.current.style.transform = `translateX(${(duration ? time / duration : 0) * width}px)`;
      }),
    [player, long, duration, from, span, width],
  );

  useEffect(() => {
    const el = canvas.current!;
    const scale = window.devicePixelRatio || 1;
    const height = el.clientHeight;
    el.width = width * scale;
    el.height = height * scale;
    if (!data || !width) return;
    const ctx = el.getContext("2d")!;
    ctx.scale(scale, scale);
    ctx.fillStyle = "#77726a";
    const bars = Math.floor(width / BAR);
    for (let i = 0; i < bars; i++) {
      const a = Math.floor((from + (i / bars) * span) * data.rate);
      const b = Math.max(a + 1, Math.floor((from + ((i + 1) / bars) * span) * data.rate));
      let level = 0;
      for (let k = a; k < b && k < data.peaks.length; k++) level = Math.max(level, data.peaks[k]);
      const h = Math.max(2, level * (height - 8));
      ctx.fillRect(i * BAR, (height - h) / 2, BAR - 1, h);
    }
  }, [data, width, from, span]);

  const drag = useCallback(
    (start: number, length: number) => (e: PointerEvent<HTMLElement>) => {
      if (e.type === "pointerdown") e.currentTarget.setPointerCapture(e.pointerId);
      else if (!e.currentTarget.hasPointerCapture(e.pointerId)) return;
      const box = e.currentTarget.getBoundingClientRect();
      const at = Math.min(1, Math.max(0, (e.clientX - box.left) / box.width));
      player.seek(start + at * length);
    },
    [player],
  );
  const onMap = drag(0, duration);
  const onWave = drag(from, span);

  return (
    <div className="select-none">
      {long && (
        <div className="relative mb-1 h-4 cursor-pointer touch-none" onPointerDown={onMap} onPointerMove={onMap} title="Kaydın tamamı">
          <div className="absolute inset-x-0 top-1.5 h-1 rounded-full bg-line" />
          <div
            className="absolute top-1.5 h-1 rounded-full bg-muted"
            style={{ left: `${(from / duration) * 100}%`, width: `${(span / duration) * 100}%` }}
          />
          <div ref={mapNeedle} className="absolute top-0 left-0 h-4 w-0.5 bg-pen" />
        </div>
      )}
      <div className="relative h-20 cursor-pointer touch-none" onPointerDown={onWave} onPointerMove={onWave}>
        <canvas ref={canvas} className="block h-full w-full" />
        <div ref={needle} className="pointer-events-none absolute top-0 left-0 h-full w-0.5 bg-pen" />
      </div>
    </div>
  );
}
