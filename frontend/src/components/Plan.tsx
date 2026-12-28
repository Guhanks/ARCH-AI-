import { useMemo } from "react";
import type { Floor, Opening, Point, Wall } from "../api/types";
import { centreline, openingEnds, path, polygonPath } from "../lib/plan";
import { Mark, usePx } from "./PlanCanvas";

const UNSURE = 0.7;
export const OPENING_COLOR = { DOOR: "#b5611a", WINDOW: "#1b74ad", VENTILATOR: "#23807c", OPENING: "#a78100" };

/** One floor of the building model. Marks what was recognised with little confidence. */
export function FloorPlanShapes({ floor, selected, highlight, onPick, quiet }: {
  floor: Floor; selected?: string | null; highlight?: Set<string>; onPick?: (id: string) => void; quiet?: boolean;
}) {
  const px = usePx();
  const walls = useMemo(() => new Map(floor.walls.map((w) => [w.wall_id, w])), [floor]);
  const pick = (id: string) => (onPick ? { onPointerUp: (e: React.PointerEvent) => { e.preventDefault(); onPick(id); }, className: "cursor-pointer" } : {});
  const color = (id: string, base: string) => (id === selected ? "#1b74ad" : highlight?.has(id) ? "#c2352a" : base);
  return (
    <g strokeLinejoin="round">
      {floor.rooms.map((r) => <path key={r.room_id} d={polygonPath(r.boundary)} fillRule="evenodd" fill={r.room_id === selected ? "#cfe3f1" : highlight?.has(r.room_id) ? "#f6d9d5" : "#f4f1ea"} fillOpacity={0.85} {...pick(r.room_id)} />)}
      {floor.voids.map((v) => <path key={v.void_id} d={polygonPath(v.boundary)} fillRule="evenodd" fill={v.void_id === selected ? "#cfe3f1" : v.open_to_sky ? "#dcebd6" : "#e8e3f0"} {...pick(v.void_id)} />)}
      {floor.stairs.map((s) => <path key={s.stair_id} d={polygonPath(s.boundary)} fill="none" stroke="#23807c" strokeDasharray="4 3" vectorEffect="non-scaling-stroke" />)}
      {floor.walls.map((w) => (
        <path key={w.wall_id} d={path(centreline(w))} fill="none" strokeWidth={w.thickness} strokeLinecap="square"
          stroke={color(w.wall_id, unsure(w) ? "#a86a10" : w.wall_type === "INTERNAL" ? "#5b6b76" : "#15222e")} {...pick(w.wall_id)} />
      ))}
      {floor.columns.map((c) => <path key={c.column_id} d={polygonPath(c.boundary)} fill="#7a3f8f" />)}
      {floor.openings.map((o) => <OpeningShape key={o.opening_id} o={o} wall={walls.get(o.wall_id)!} color={color(o.opening_id, OPENING_COLOR[o.opening_type])} unsure={unsure(o)} bind={pick(o.opening_id)} />)}
      {!quiet && floor.rooms.map((r) => {
        const at = (r.label_position ?? middle(r.boundary.exterior as Point[])) as Point;
        return Math.sqrt(r.area) / px > 45 && (
          <g key={r.room_id}><Mark at={at} dy={-7} bold>{r.label ?? "No name"}</Mark><Mark at={at} dy={8} size={11} color="#55646f">{r.area.toFixed(1)} m²</Mark></g>
        );
      })}
      {!quiet && floor.voids.map((v) => <Mark key={v.void_id} at={(v.label_position ?? middle(v.boundary.exterior as Point[])) as Point} color="#39622c">{v.label ?? "Open space"}</Mark>)}
    </g>
  );
}

function OpeningShape({ o, wall, color, unsure: doubt, bind }: { o: Opening; wall: Wall; color: string; unsure: boolean; bind: object }) {
  const px = usePx();
  const d = path(openingEnds(o, wall));
  return (
    <g {...bind}>
      <path d={d} stroke="#fff" strokeWidth={wall.thickness * 1.04} fill="none" />
      <path d={d} stroke={color} strokeWidth={Math.max(wall.thickness * 0.34, 3 * px)} fill="none" />
      {doubt && <circle cx={o.center[0]} cy={o.center[1]} r={9 * px} fill="none" stroke="#d98a00" strokeWidth={2} vectorEffect="non-scaling-stroke" />}
      <path d={d} stroke="transparent" strokeWidth={Math.max(wall.thickness, 14 * px)} fill="none" />
    </g>
  );
}

const unsure = (x: Wall | Opening) => (x.provenance.confidence ?? 1) < UNSURE;

function middle(ring: Point[]): Point {
  let [a, x, y] = [0, 0, 0];
  ring.forEach((p, i) => {
    const q = ring[(i + 1) % ring.length];
    const c = p[0] * q[1] - q[0] * p[1];
    a += c; x += (p[0] + q[0]) * c; y += (p[1] + q[1]) * c;
  });
  return a ? [x / (3 * a), y / (3 * a)] : ring[0];
}
