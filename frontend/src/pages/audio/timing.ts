import type { Peaks, TimedWord } from "./types";

export type Token = { from: number; to: number; start: number; end: number };

/** Loudness above this share of the clip's peak counts as speech. */
const SPEECH = 0.07;

const letters = (s: string) => s.replace(/\s/g, "").length;

/** Maps "share of the text already said" (0..1) to seconds. */
type Clock = (share: number) => number;

function interpolate(xs: number[], ys: number[]): Clock {
  return (x) => {
    let lo = 0;
    let hi = xs.length - 1;
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if (xs[mid] <= x) lo = mid;
      else hi = mid;
    }
    const span = xs[hi] - xs[lo];
    return span <= 0 ? ys[lo] : ys[lo] + ((x - xs[lo]) / span) * (ys[hi] - ys[lo]);
  };
}

/** Real timestamps from the data. Keeps working after edits because it maps by share of text. */
function measuredClock(words: TimedWord[]): Clock {
  const total = words.reduce((n, w) => n + letters(w.text), 0) || 1;
  const xs: number[] = [];
  const ys: number[] = [];
  let said = 0;
  for (const w of words) {
    xs.push(said / total);
    ys.push(w.start);
    said += letters(w.text);
    xs.push(said / total);
    ys.push(w.end);
  }
  return interpolate(xs, ys);
}

/** No timestamps: spread the text over the parts of the clip that contain sound. */
function estimatedClock({ peaks, rate, duration }: Peaks): Clock {
  const xs = [0];
  const ys = [0];
  let heard = 0;
  for (let i = 0; i < peaks.length; i++) {
    if (peaks[i] > SPEECH) heard++;
    xs.push(heard);
    ys.push(Math.min((i + 1) / rate, duration));
  }
  if (!heard) return (share) => share * duration;
  return interpolate(
    xs.map((x) => x / heard),
    ys,
  );
}

export function timeline(text: string, words: TimedWord[], peaks: Peaks | null): Token[] {
  const clock = words.length ? measuredClock(words) : peaks ? estimatedClock(peaks) : null;
  const found = [...text.matchAll(/\S+/g)];
  const total = found.reduce((n, m) => n + m[0].length, 0) || 1;
  let said = 0;
  return found.map((m) => {
    const start = clock ? clock(said / total) : 0;
    said += m[0].length;
    return { from: m.index, to: m.index + m[0].length, start, end: clock ? clock(said / total) : 0 };
  });
}

/** Index of the word being said at `time`, or -1 before the first one. */
export function tokenAt(tokens: Token[], time: number): number {
  let lo = 0;
  let hi = tokens.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (tokens[mid].start <= time) lo = mid + 1;
    else hi = mid;
  }
  return lo - 1;
}

export function clockText(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const tail = `${String(s % 60).padStart(2, "0")}`;
  return h ? `${h}:${String(m).padStart(2, "0")}:${tail}` : `${m}:${tail}`;
}
