/** Normalised 0..1, top-left origin, relative to the upright image. */
export type Rect = { x: number; y: number; w: number; h: number };
export type Box = Rect & { id: string; group_id: string };
export type Group = { id: string; name: string; color: string };
export type Labels = { boxes: Box[]; done: boolean; revision: number };
export type ImageInfo = { name: string; width: number; height: number; labels: Labels };
export type ImageItem = { name: string; done: boolean; boxes: number };
export type Project = {
  id: string;
  path: string;
  label: string;
  total: number;
  done: number;
  boxes: number;
  error: string | null;
};
export type Size = { width: number; height: number };
export type Point = { x: number; y: number };

export const newId = () => crypto.randomUUID().slice(0, 12);
