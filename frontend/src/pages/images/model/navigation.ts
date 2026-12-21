import type { ImageItem } from "./types";

/** "review": has boxes but is not marked done yet, such as images an agent labelled. */
export type Filter = "all" | "open" | "review";

export const passes = (i: ImageItem, filter: Filter) =>
  filter === "all" || (!i.done && (filter === "open" || i.boxes > 0));

/** Next image in a direction that passes the filter. */
export function neighbour(images: ImageItem[], current: string, step: 1 | -1, filter: Filter): string | null {
  const from = images.findIndex((i) => i.name === current);
  for (let i = from + step; i >= 0 && i < images.length; i += step) {
    if (passes(images[i], filter)) return images[i].name;
  }
  return null;
}

export function firstToOpen(images: ImageItem[], ...wanted: (string | null | undefined)[]): string | null {
  const known = new Set(images.map((i) => i.name));
  const asked = wanted.find((n) => n && known.has(n));
  return asked ?? images.find((i) => !i.done)?.name ?? images[0]?.name ?? null;
}
