import { useImperativeHandle, useRef, useState, type PointerEvent, type Ref, type RefObject } from "react";
import {
  between, bigEnough, boxesAt, handleAt, HANDLE_CURSOR, moved, resized, reveal, toImage, toScreen, zoomToRect, type Handle,
} from "../model/geometry";
import { groupOf, UNKNOWN } from "../model/groups";
import type { Box, Group, Point, Rect, Size } from "../model/types";
import { useSpaceHeld } from "../hooks/useKeys";
import { BoxShape, BoxTag } from "./BoxShape";
import { useViewport } from "./useViewport";

export type CanvasHandle = {
  fit(): void;
  zoom(factor: number): void;
  zoomTo(rect: Rect): void;
  reveal(rect: Rect): void;
  /** Where the mouse is on the image (0..1), or null when it is not over the image. */
  pointer(): Point | null;
  /** Drops the drag in progress. False when there was none. */
  cancel(): boolean;
};

type Gesture =
  | { kind: "pan"; last: Point }
  | (Drag & { kind: "draw" })
  | (Drag & { kind: "move"; box: Box; under: Box[]; wasSelected: boolean })
  | (Drag & { kind: "resize"; box: Box; handle: Handle });

/** `from` is on the image, so zooming in the middle of a drag keeps its anchor. */
type Drag = { start: Point; from: Point; live: boolean };
type Draft = { id: string | null; rect: Rect };

/** Pointer travel, in screen pixels, that turns a click into a drag. */
const SLACK = 3;
const TAG_WIDTH = 40;

/**
 * Drawing without modes: an empty spot draws, a box moves, its edges resize.
 * Shift draws even on top of another box.
 */
export function Canvas(props: {
  ref?: Ref<CanvasHandle>;
  /** Last mouse position over the canvas. Owned by the page, because the canvas is rebuilt per image. */
  mouse: RefObject<Point | null>;
  src: string;
  image: Size;
  boxes: Box[];
  groups: Group[];
  activeGroup: Group | null;
  selectedId: string | null;
  hoverId: string | null;
  /** A drawn box still waiting for its first group. */
  waiting: Rect | null;
  onSelect: (id: string | null) => void;
  onHover: (id: string | null) => void;
  onDraw: (rect: Rect) => void;
  onChange: (box: Box) => void;
  onTooSmall: () => void;
}) {
  const { image, boxes, groups, selectedId, hoverId, onSelect, onHover } = props;
  const { ref: area, port, view, change, zoom, pan, fit } = useViewport(image);
  const space = useSpaceHeld();
  const gesture = useRef<Gesture | null>(null);
  const [draft, paintDraft] = useState<Draft | null>(null);
  const draftNow = useRef<Draft | null>(null);
  const setDraft = (next: Draft | null) => {
    draftNow.current = next;
    paintDraft(next);
  };
  const mouse = props.mouse;
  const [cursor, setCursor] = useState("crosshair");
  const lineX = useRef<HTMLDivElement>(null);
  const lineY = useRef<HTMLDivElement>(null);
  const selected = boxes.find((b) => b.id === selectedId) ?? null;

  const cancel = () => {
    const had = gesture.current !== null;
    gesture.current = null;
    setDraft(null);
    return had;
  };
  useImperativeHandle(props.ref, () => ({
    fit,
    zoom: (factor) => zoom(factor),
    zoomTo: (rect) => change((_, p) => zoomToRect(rect, image, p)),
    reveal: (rect) => change((v, p) => reveal(v, rect, image, p)),
    pointer: () => {
      if (!mouse.current || !view || gesture.current) return null;
      const p = toImage(mouse.current, view, image);
      return p.x >= 0 && p.y >= 0 && p.x <= 1 && p.y <= 1 ? p : null;
    },
    cancel,
  }));

  const local = (e: PointerEvent): Point => {
    const r = area.current!.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top };
  };

  const target = (at: Point, forceDraw: boolean) => {
    if (!view || forceDraw) return { handle: null, under: [] as Box[] };
    const handle = selected && handleAt(at, toScreen(selected, view, image));
    return { handle, under: boxesAt(at, boxes, view, image) };
  };

  const crosshair = (at: Point | null) => {
    for (const [line, move] of [
      [lineX.current, at && `translateX(${at.x}px)`],
      [lineY.current, at && `translateY(${at.y}px)`],
    ] as const) {
      if (!line) continue;
      line.style.opacity = move ? "1" : "0";
      if (move) line.style.transform = move;
    }
  };

  const down = (e: PointerEvent) => {
    if (!view || gesture.current) return;
    const at = local(e);
    const drag: Drag = { start: at, from: toImage(at, view, image), live: false };
    if (e.button === 1 || (e.button === 0 && space)) {
      gesture.current = { kind: "pan", last: at };
    } else if (e.button === 0) {
      const { handle, under } = target(at, e.shiftKey);
      if (selected && handle) {
        gesture.current = { ...drag, kind: "resize", box: selected, handle };
      } else if (under.length) {
        const wasSelected = under.some((b) => b.id === selectedId);
        const box = wasSelected ? selected! : under[0];
        gesture.current = { ...drag, kind: "move", box, under, wasSelected };
        onSelect(box.id);
      } else {
        gesture.current = { ...drag, kind: "draw" };
      }
    } else return;
    // Leaves a focused text box, so shortcuts work again right after drawing.
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
    e.preventDefault();
    e.currentTarget.setPointerCapture(e.pointerId);
  };

  const hover = (at: Point, forceDraw: boolean) => {
    const { handle, under } = target(at, forceDraw);
    setCursor(handle ? HANDLE_CURSOR[handle] : under.length ? "move" : "crosshair");
    const id = under.some((b) => b.id === selectedId) ? selectedId : (under[0]?.id ?? null);
    if (id !== hoverId) onHover(id);
    crosshair(handle || under.length || space ? null : at);
  };

  const move = (e: PointerEvent) => {
    if (!view) return;
    const at = local(e);
    mouse.current = at;
    const g = gesture.current;
    if (!g) return hover(at, e.shiftKey);
    if (g.kind === "pan") {
      pan(at.x - g.last.x, at.y - g.last.y);
      g.last = at;
      return;
    }
    if (g.kind === "draw") crosshair(at);
    if (!g.live && Math.hypot(at.x - g.start.x, at.y - g.start.y) < SLACK) return;
    if (!g.live && g.kind === "draw") onSelect(null);
    g.live = true;
    const { from } = g;
    const to = toImage(at, view, image);
    if (g.kind === "draw") setDraft({ id: null, rect: between(from, to) });
    else if (g.kind === "move") setDraft({ id: g.box.id, rect: moved(g.box, to.x - from.x, to.y - from.y) });
    else setDraft({ id: g.box.id, rect: resized(g.box, g.handle, to.x - from.x, to.y - from.y) });
  };

  const up = (e: PointerEvent) => {
    const g = gesture.current;
    if (g) move(e);
    const rect = draftNow.current?.rect;
    cancel();
    if (!g || g.kind === "pan") return;
    if (!g.live) {
      if (g.kind === "draw") onSelect(null);
      // A second click on stacked boxes picks the next one underneath.
      if (g.kind === "move" && g.wasSelected && g.under.length > 1) {
        onSelect(g.under[(g.under.findIndex((b) => b.id === g.box.id) + 1) % g.under.length].id);
      }
      return;
    }
    if (!rect) return;
    if (!bigEnough(rect, image)) return props.onTooSmall();
    if (g.kind === "draw") props.onDraw(rect);
    else props.onChange({ ...g.box, x: rect.x, y: rect.y, w: rect.w, h: rect.h });
  };

  const shown = view
    ? boxes.map((box) => ({
        box,
        group: groupOf(groups, box.group_id),
        rect: toScreen(draft?.id === box.id ? draft.rect : box, view, image),
      }))
    : [];
  // The selected box is painted last so its corners stay on top.
  shown.sort((a, b) => Number(a.box.id === selectedId) - Number(b.box.id === selectedId));
  const fresh = draft && draft.id === null ? draft.rect : props.waiting;
  const pixels = (r: Rect) => `${Math.round(r.w * image.width)} × ${Math.round(r.h * image.height)}`;

  return (
    <div
      ref={area}
      role="application"
      aria-label="Etiketleme tuvali"
      className="absolute inset-0 touch-none overflow-hidden select-none"
      style={{ cursor: space ? "grab" : cursor }}
      onMouseDown={(e) => e.button === 1 && e.preventDefault()}
      onPointerDown={down}
      onPointerMove={move}
      onPointerUp={up}
      onPointerCancel={cancel}
      onPointerLeave={() => {
        mouse.current = null;
        crosshair(null);
        if (!gesture.current && hoverId) onHover(null);
      }}
      onDragStart={(e) => e.preventDefault()}
    >
      {view && port && (
        <>
          <img
            src={props.src}
            alt=""
            decoding="sync"
            draggable={false}
            className="pointer-events-none absolute top-0 left-0 max-w-none origin-top-left"
            style={{
              width: image.width,
              height: image.height,
              transform: `translate(${view.x}px, ${view.y}px) scale(${view.scale})`,
              imageRendering: view.scale >= 3 ? "pixelated" : "auto",
            }}
          />
          <svg className="pointer-events-none absolute inset-0" width={port.width} height={port.height}>
            {shown.map(({ box, group, rect }) => (
              <BoxShape
                key={box.id}
                rect={rect}
                color={group.color}
                selected={box.id === selectedId}
                hovered={box.id === hoverId}
                handles={box.id === selectedId && !draft}
              />
            ))}
            {fresh && <BoxShape rect={toScreen(fresh, view, image)} color={(props.activeGroup ?? UNKNOWN).color} selected />}
          </svg>
          {shown.map(({ box, group, rect }) => {
            const focus = box.id === selectedId || box.id === hoverId;
            const visible = rect.x + rect.w > 0 && rect.y + rect.h > 0 && rect.x < port.width && rect.y < port.height;
            if (!visible || (!focus && rect.w < TAG_WIDTH)) return null;
            const note = draft?.id === box.id ? pixels(draft.rect) : undefined;
            return <BoxTag key={box.id} rect={rect} group={group} raised={box.id === selectedId} note={note} />;
          })}
          {draft && draft.id === null && (
            <BoxTag rect={toScreen(draft.rect, view, image)} group={props.activeGroup ?? { ...UNKNOWN, name: "Yeni" }} note={pixels(draft.rect)} />
          )}
        </>
      )}
      <div ref={lineX} className="pointer-events-none absolute inset-y-0 left-0 w-px bg-white/40 opacity-0" />
      <div ref={lineY} className="pointer-events-none absolute inset-x-0 top-0 h-px bg-white/40 opacity-0" />
    </div>
  );
}
