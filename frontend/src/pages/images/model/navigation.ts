import type { ImageItem } from "./types";

/** Next image in a direction. With `openOnly`, images already marked done are skipped. */
export function neighbour(images: ImageItem[], current: string, step: 1 | -1, openOnly: boolean): string | null {
  const from = images.findIndex((i) => i.name === current);
  for (let i = from + step; i >= 0 && i < images.length; i += step) {
    if (!openOnly || !images[i].done) return images[i].name;
  }
  return null;
}

export function firstToOpen(images: ImageItem[], ...wanted: (string | null | undefined)[]): string | null {
  const known = new Set(images.map((i) => i.name));
  const asked = wanted.find((n) => n && known.has(n));
  return asked ?? images.find((i) => !i.done)?.name ?? images[0]?.name ?? null;
}
