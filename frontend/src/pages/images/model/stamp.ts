import { moved } from "./geometry";
import { newId, type Box, type Point, type Rect } from "./types";

export type Share = { w: number; h: number };

/** Used until the group has a size of its own. */
export const FIRST_SIZE: Share = { w: 0.1, h: 0.1 };

/** A box of the given size centred on a point, pushed back inside the image at its edges. */
export const stampAt = (at: Point, { w, h }: Share): Rect => moved({ x: at.x - w / 2, y: at.y - h / 2, w, h }, 0, 0);

const near = (a: number, b: number) => Math.abs(a - b) < 1e-4;

/** Copies boxes to another image. The ones already there are skipped, so a second press adds nothing. */
export function copied(from: Box[], into: Box[]): Box[] {
  const same = (a: Box, b: Box) =>
    a.group_id === b.group_id && near(a.x, b.x) && near(a.y, b.y) && near(a.w, b.w) && near(a.h, b.h);
  return from.filter((b) => !into.some((o) => same(b, o))).map((b) => ({ ...b, id: newId() }));
}
