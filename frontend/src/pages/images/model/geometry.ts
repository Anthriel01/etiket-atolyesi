import type { Box, Point, Rect, Size } from "./types";

/** Screen position of the image: screen = offset + imagePixel * scale. */
export type View = { scale: number; x: number; y: number };

/** Which edges a handle moves: "n", "se"... */
export type Handle = "n" | "s" | "e" | "w" | "ne" | "nw" | "se" | "sw";

const MAX_SCALE = 40;
/** Smallest box side that is kept, in image pixels. A far drone can be only a few pixels wide. */
const MIN_SIDE = 2;
/** The server refuses anything smaller than this share of the image (`_MIN_BOX_SIZE`). */
const MIN_SHARE = 1e-5;

export const clamp = (v: number, lo: number, hi: number) => Math.min(Math.max(v, lo), hi);

// --- view ---------------------------------------------------------------

export function fitScale(image: Size, port: Size, pad = 24): number {
  const scale = Math.min((port.width - pad * 2) / image.width, (port.height - pad * 2) / image.height);
  return clamp(scale, 0.01, 4);
}

export function centred(image: Size, port: Size, scale: number): View {
  return { scale, x: (port.width - image.width * scale) / 2, y: (port.height - image.height * scale) / 2 };
}

export const fit = (image: Size, port: Size) => centred(image, port, fitScale(image, port));

/** Keeps part of the image reachable, so it can never be lost off screen. */
export function keepVisible(view: View, image: Size, port: Size): View {
  const edge = 80;
  const w = image.width * view.scale;
  const h = image.height * view.scale;
  return {
    scale: view.scale,
    x: clamp(view.x, Math.min(edge - w, port.width - w), Math.max(port.width - edge, 0)),
    y: clamp(view.y, Math.min(edge - h, port.height - h), Math.max(port.height - edge, 0)),
  };
}

/** Zooms so that the image point under `at` stays under it. */
export function zoomAt(view: View, at: Point, factor: number, image: Size, port: Size): View {
  const lowest = Math.min(fitScale(image, port), 1) / 2;
  const scale = clamp(view.scale * factor, lowest, MAX_SCALE);
  const k = scale / view.scale;
  return keepVisible({ scale, x: at.x - (at.x - view.x) * k, y: at.y - (at.y - view.y) * k }, image, port);
}

/** Brings a box to roughly a third of the viewport. */
export function zoomToRect(rect: Rect, image: Size, port: Size): View {
  const w = rect.w * image.width;
  const h = rect.h * image.height;
  const scale = clamp(Math.min(port.width / w, port.height / h) / 3, fitScale(image, port), 16);
  return {
    scale,
    x: port.width / 2 - (rect.x * image.width + w / 2) * scale,
    y: port.height / 2 - (rect.y * image.height + h / 2) * scale,
  };
}

/** Pans only when the box is not already on screen. */
export function reveal(view: View, rect: Rect, image: Size, port: Size): View {
  const s = toScreen(rect, view, image);
  const cx = s.x + s.w / 2;
  const cy = s.y + s.h / 2;
  if (cx >= 0 && cy >= 0 && cx <= port.width && cy <= port.height) return view;
  return { scale: view.scale, x: view.x + port.width / 2 - cx, y: view.y + port.height / 2 - cy };
}

export function toImage(at: Point, view: View, image: Size): Point {
  return { x: (at.x - view.x) / (image.width * view.scale), y: (at.y - view.y) / (image.height * view.scale) };
}

export function toScreen(rect: Rect, view: View, image: Size): Rect {
  const kx = image.width * view.scale;
  const ky = image.height * view.scale;
  return { x: view.x + rect.x * kx, y: view.y + rect.y * ky, w: rect.w * kx, h: rect.h * ky };
}

// --- boxes (normalised) ---------------------------------------------------

const unit = (v: number) => clamp(v, 0, 1);

export function between(a: Point, b: Point): Rect {
  const x = unit(Math.min(a.x, b.x));
  const y = unit(Math.min(a.y, b.y));
  return { x, y, w: unit(Math.max(a.x, b.x)) - x, h: unit(Math.max(a.y, b.y)) - y };
}

export function moved<T extends Rect>(rect: T, dx: number, dy: number): T {
  return { ...rect, x: clamp(rect.x + dx, 0, 1 - rect.w), y: clamp(rect.y + dy, 0, 1 - rect.h) };
}

/** Moves the edges named by the handle. Dragging past the opposite edge flips the box. */
export function resized<T extends Rect>(rect: T, handle: Handle, dx: number, dy: number): T {
  const left = rect.x + (handle.includes("w") ? dx : 0);
  const right = rect.x + rect.w + (handle.includes("e") ? dx : 0);
  const top = rect.y + (handle.includes("n") ? dy : 0);
  const bottom = rect.y + rect.h + (handle.includes("s") ? dy : 0);
  return { ...rect, ...between({ x: left, y: top }, { x: right, y: bottom }) };
}

export const bigEnough = (rect: Rect, image: Size) =>
  Math.min(rect.w, rect.h) >= MIN_SHARE &&
  rect.w * image.width >= MIN_SIDE - 1e-6 &&
  rect.h * image.height >= MIN_SIDE - 1e-6;

/** Boxes under a screen point, smallest first, so a small object inside a large one stays reachable. */
export function boxesAt(at: Point, boxes: Box[], view: View, image: Size, reach = 12): Box[] {
  return boxes
    .filter((b) => {
      const s = toScreen(b, view, image);
      const px = Math.max(0, (reach - s.w) / 2);
      const py = Math.max(0, (reach - s.h) / 2);
      return at.x >= s.x - px && at.x <= s.x + s.w + px && at.y >= s.y - py && at.y <= s.y + s.h + py;
    })
    .sort((a, b) => a.w * a.h - b.w * b.h);
}

/** Edge zones sit mostly outside the box, so even a tiny box keeps an inside to grab. */
export function handleAt(at: Point, screen: Rect, outer = 9): Handle | null {
  const zone = (v: number, start: number, length: number): "lo" | "hi" | "mid" | null => {
    const inner = Math.min(6, length / 4);
    if (v < start - outer || v > start + length + outer) return null;
    if (v <= start + inner) return "lo";
    if (v >= start + length - inner) return "hi";
    return "mid";
  };
  const h = zone(at.x, screen.x, screen.w);
  const v = zone(at.y, screen.y, screen.h);
  if (!h || !v) return null;
  const name = (v === "lo" ? "n" : v === "hi" ? "s" : "") + (h === "lo" ? "w" : h === "hi" ? "e" : "");
  return (name || null) as Handle | null;
}

export const HANDLE_CURSOR: Record<Handle, string> = {
  n: "ns-resize",
  s: "ns-resize",
  e: "ew-resize",
  w: "ew-resize",
  ne: "nesw-resize",
  sw: "nesw-resize",
  nw: "nwse-resize",
  se: "nwse-resize",
};
