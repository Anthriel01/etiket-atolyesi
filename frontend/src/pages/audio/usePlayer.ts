import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";

const stored = (key: string, fallback: number) => Number(localStorage.getItem(key)) || fallback;

export type Region = { from: number; to: number };

/** Wraps one audio element. Time goes to subscribers every frame, never through React state. */
export function usePlayer(src: string | null, autoplay: boolean) {
  const audio = useMemo(() => new Audio(), []);
  const listeners = useRef(new Set<(time: number) => void>());
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeedState] = useState(() => stored("ses.hiz", 1));
  const wantPlay = useRef(false);
  const [loop, setLoopState] = useState<Region | null>(null);
  const region = useRef<Region | null>(null);

  const emit = useCallback(() => listeners.current.forEach((f) => f(audio.currentTime)), [audio]);

  useEffect(() => {
    let frame = 0;
    const tick = () => {
      const r = region.current;
      if (r && audio.currentTime >= r.to) audio.currentTime = r.from;
      emit();
      frame = requestAnimationFrame(tick);
    };
    const onPlay = () => {
      setPlaying(true);
      cancelAnimationFrame(frame);
      tick();
    };
    const onStop = () => {
      setPlaying(false);
      cancelAnimationFrame(frame);
      emit();
    };
    const onEnded = () => {
      if (!region.current) return onStop();
      audio.currentTime = region.current.from;
      void audio.play();
    };
    const onError = () => audio.getAttribute("src") && toast.error("Bu ses çalınamadı.");
    audio.addEventListener("play", onPlay);
    audio.addEventListener("pause", onStop);
    audio.addEventListener("ended", onEnded);
    audio.addEventListener("seeked", emit);
    audio.addEventListener("error", onError);
    return () => {
      cancelAnimationFrame(frame);
      audio.pause();
      audio.removeAttribute("src");
      audio.removeEventListener("play", onPlay);
      audio.removeEventListener("pause", onStop);
      audio.removeEventListener("ended", onEnded);
      audio.removeEventListener("seeked", emit);
      audio.removeEventListener("error", onError);
    };
  }, [audio, emit]);

  const setLoop = useCallback(
    (next: Region | null) => {
      region.current = next;
      setLoopState(next);
      if (next && (audio.currentTime < next.from || audio.currentTime >= next.to)) audio.currentTime = next.from;
    },
    [audio],
  );

  const start = useCallback(() => audio.play().catch(() => undefined), [audio]);

  useEffect(() => {
    audio.pause();
    setLoop(null);
    if (!src) return;
    audio.src = src;
    audio.playbackRate = speed;
    audio.defaultPlaybackRate = speed;
    emit();
    // The first clip waits for the user; later ones follow the "keep playing" choice.
    if (wantPlay.current && autoplay) start();
    // speed and autoplay are read when a clip loads, they must not reload it
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [src, audio, emit, start, setLoop]);

  const setSpeed = useCallback(
    (v: number) => {
      audio.playbackRate = v;
      audio.defaultPlaybackRate = v;
      localStorage.setItem("ses.hiz", String(v));
      setSpeedState(v);
    },
    [audio],
  );

  return useMemo(
    () => ({
      playing,
      speed,
      setSpeed,
      loop,
      setLoop,
      /** Repeats what was just heard, or stops repeating. */
      loopLast: (seconds: number) => {
        if (region.current) return setLoop(null);
        const to = Math.max(audio.currentTime, Math.min(1, audio.duration || 1));
        setLoop({ from: Math.max(0, to - seconds), to });
        audio.currentTime = Math.max(0, to - seconds);
        wantPlay.current = true;
        void start();
      },
      toggle: () => {
        wantPlay.current = true;
        if (audio.paused) start();
        else audio.pause();
      },
      seek: (time: number) => {
        audio.currentTime = Math.max(0, Math.min(time, audio.duration || time));
        emit();
      },
      skip: (by: number) => {
        audio.currentTime = Math.max(0, Math.min(audio.currentTime + by, audio.duration || 0));
        emit();
      },
      subscribe: (f: (time: number) => void) => {
        listeners.current.add(f);
        f(audio.currentTime);
        return () => void listeners.current.delete(f);
      },
    }),
    [audio, playing, speed, setSpeed, loop, setLoop, start, emit],
  );
}

export type Player = ReturnType<typeof usePlayer>;
