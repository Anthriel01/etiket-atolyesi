/** Undo history as plain data. `tag` merges a run of the same small step (nudging) into one undo. */
export type History<T> = { past: T[]; present: T; future: T[]; tag?: string };

const LIMIT = 200;

export const startHistory = <T>(present: T): History<T> => ({ past: [], present, future: [] });

export function push<T>(h: History<T>, next: T, tag?: string): History<T> {
  if (next === h.present) return h;
  if (tag && tag === h.tag) return { ...h, present: next, future: [] };
  return { past: [...h.past, h.present].slice(-LIMIT), present: next, future: [], tag };
}

export function undo<T>(h: History<T>): History<T> {
  if (!h.past.length) return h;
  return { past: h.past.slice(0, -1), present: h.past[h.past.length - 1], future: [h.present, ...h.future] };
}

export function redo<T>(h: History<T>): History<T> {
  if (!h.future.length) return h;
  return { past: [...h.past, h.present], present: h.future[0], future: h.future.slice(1) };
}

/** Rewrites every step, for example after a group is deleted. */
export const mapHistory = <T>(h: History<T>, change: (value: T) => T): History<T> => ({
  past: h.past.map(change),
  present: change(h.present),
  future: h.future.map(change),
});
