import { inkOn } from "../model/groups";
import type { Group, Rect } from "../model/types";

const HANDLE = 8;

/** One box in screen pixels. The dark line under the colour keeps it readable on bright sky. */
export function BoxShape(props: { rect: Rect; color: string; selected?: boolean; hovered?: boolean; handles?: boolean }) {
  const { x, y, w, h } = props.rect;
  const width = props.selected ? 2 : 1.5;
  return (
    <g>
      <rect x={x} y={y} width={w} height={h} fill={props.hovered && !props.selected ? props.color : "none"} fillOpacity={0.14} stroke="#000" strokeOpacity={0.55} strokeWidth={width + 2} />
      <rect x={x} y={y} width={w} height={h} fill="none" stroke={props.color} strokeWidth={width} />
      {props.handles && corners(props.rect).map(([cx, cy]) => (
        <rect key={`${cx},${cy}`} x={cx - HANDLE / 2} y={cy - HANDLE / 2} width={HANDLE} height={HANDLE} fill="#fff" stroke="#000" strokeWidth={1} />
      ))}
    </g>
  );
}

/** On a tiny box the corner marks step outside, so they never hide the object. */
function corners({ x, y, w, h }: Rect): [number, number][] {
  const out = Math.min(w, h) < 28 ? HANDLE / 2 + 1 : 0;
  return [
    [x - out, y - out],
    [x + w + out, y - out],
    [x - out, y + h + out],
    [x + w + out, y + h + out],
  ];
}

export function BoxTag({ rect, group, raised, note }: { rect: Rect; group: Group; raised?: boolean; note?: string }) {
  const lift = raised ? 10 : 3;
  const above = rect.y - lift - 18 >= 0;
  return (
    <div
      className="pointer-events-none absolute top-0 left-0 max-w-48 truncate rounded-[4px] px-1.5 text-[12px] leading-[18px] font-semibold"
      style={{
        transform: `translate(${Math.max(rect.x - 1, 0)}px, ${above ? rect.y - lift - 18 : rect.y + rect.h + lift}px)`,
        background: group.color,
        color: inkOn(group.color),
      }}
    >
      {group.name}
      {note && <span className="font-normal"> {note}</span>}
    </div>
  );
}
