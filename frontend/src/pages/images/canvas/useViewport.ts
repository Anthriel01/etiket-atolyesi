import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { clamp, fit, keepVisible, zoomAt, type View } from "../model/geometry";
import type { Point, Size } from "../model/types";

/** Size of the drawing area and the current pan/zoom. While nothing is zoomed the image stays fitted. */
export function useViewport(image: Size) {
  const ref = useRef<HTMLDivElement>(null);
  const [port, setPort] = useState<Size | null>(null);
  const [custom, setCustom] = useState<View | null>(null);
  const { width, height } = image;
  const fitted = useMemo(() => port && fit({ width, height }, port), [width, height, port]);
  const view = custom ?? fitted;

  useLayoutEffect(() => {
    const el = ref.current!;
    const measure = () => setPort({ width: el.clientWidth, height: el.clientHeight });
    measure();
    const watch = new ResizeObserver(measure);
    watch.observe(el);
    return () => watch.disconnect();
  }, []);

  const change = (next: (view: View, port: Size) => View) => {
    if (port && fitted) setCustom((v) => next(v ?? fitted, port));
  };
  const zoom = (factor: number, at?: Point) =>
    change((v, p) => zoomAt(v, at ?? { x: p.width / 2, y: p.height / 2 }, factor, image, p));

  const wheel = useRef(zoom);
  useEffect(() => {
    wheel.current = zoom;
  });
  useEffect(() => {
    const el = ref.current!;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const box = el.getBoundingClientRect();
      const amount = clamp(e.deltaY * (e.deltaMode === 1 ? 33 : 1), -120, 120);
      // Trackpad pinches arrive as ctrl+wheel with much smaller steps.
      wheel.current(Math.exp(-amount * (e.ctrlKey ? 0.01 : 0.0022)), { x: e.clientX - box.left, y: e.clientY - box.top });
    };
    // React attaches wheel listeners as passive, which cannot stop the page from scrolling.
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, []);

  return {
    ref,
    port,
    view,
    change,
    zoom,
    pan: (dx: number, dy: number) =>
      change((v, p) => keepVisible({ scale: v.scale, x: v.x + dx, y: v.y + dy }, image, p)),
    fit: () => setCustom(null),
  };
}
