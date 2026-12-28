/** Plan geometry shared by the drawing, geometry and orientation screens. Metres, Y up. */
import type { Facade, Opening, Point, Polygon, Uabm, Wall } from "../api/types";

export type Box = [number, number, number, number];

export function arcPoints(a: NonNullable<Wall["arc"]>): Point[] {
  const sweep = (((a.end_angle - a.start_angle) % 360) + 360) % 360 || 360;
  const n = Math.max(8, Math.ceil(sweep / 4));
  return Array.from({ length: n + 1 }, (_, i) => {
    const t = ((a.start_angle + (sweep * i) / n) * Math.PI) / 180;
    return [a.center[0] + a.radius * Math.cos(t), a.center[1] + a.radius * Math.sin(t)];
  });
}

export const centreline = (w: Wall): Point[] => (w.arc ? arcPoints(w.arc) : [w.start_point as Point, w.end_point as Point]);

export const path = (points: readonly (readonly number[])[], close = false) =>
  points.map((p, i) => `${i ? "L" : "M"}${p[0]} ${p[1]}`).join("") + (close ? "Z" : "");
export const polygonPath = (p: Polygon) => path(p.exterior, true) + (p.holes ?? []).map((h) => path(h, true)).join("");

export function bounds(points: readonly (readonly number[])[]): Box | null {
  if (!points.length) return null;
  const b: Box = [Infinity, Infinity, -Infinity, -Infinity];
  for (const [x, y] of points) {
    if (x < b[0]) b[0] = x;
    if (y < b[1]) b[1] = y;
    if (x > b[2]) b[2] = x;
    if (y > b[3]) b[3] = y;
  }
  return b;
}
export const floorBounds = (u: Uabm, floorId: string): Box =>
  bounds(u.floors.find((f) => f.floor_id === floorId)?.walls.flatMap(centreline) ?? []) ?? [0, 0, 10, 10];

export const distance = (a: readonly number[], b: readonly number[]) => Math.hypot(a[0] - b[0], a[1] - b[1]);

/** Direction of a wall at the point nearest to p, with that point. */
export function nearestOnWall(w: Wall, p: Point): { point: Point; along: Point; gap: number } {
  const line = centreline(w);
  let best = { point: line[0], along: [1, 0] as Point, gap: Infinity };
  for (let i = 1; i < line.length; i++) {
    const [a, b] = [line[i - 1], line[i]];
    const [dx, dy] = [b[0] - a[0], b[1] - a[1]];
    const long = dx * dx + dy * dy || 1e-9;
    const t = Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / long));
    const q: Point = [a[0] + t * dx, a[1] + t * dy];
    const gap = distance(p, q);
    if (gap < best.gap) best = { point: q, along: [dx / Math.sqrt(long), dy / Math.sqrt(long)], gap };
  }
  return best;
}

export function openingEnds(o: Opening, wall: Wall): [Point, Point] {
  const { along } = nearestOnWall(wall, o.center as Point);
  const h = o.width / 2;
  return [
    [o.center[0] - along[0] * h, o.center[1] - along[1] * h],
    [o.center[0] + along[0] * h, o.center[1] + along[1] * h],
  ];
}

/** Ends of walls that meet, each listed once. */
export function corners(walls: Wall[]): Point[] {
  const out: Point[] = [];
  for (const w of walls)
    if (!w.arc) for (const p of [w.start_point, w.end_point] as Point[]) if (!out.some((q) => distance(p, q) < 0.02)) out.push(p);
  return out;
}

export const facadeMiddle = (f: Facade): Point => {
  let left = f.length / 2;
  for (let i = 1; i < f.path.length; i++) {
    const [a, b] = [f.path[i - 1], f.path[i]];
    const d = distance(a, b);
    if (left <= d) return [a[0] + ((b[0] - a[0]) * left) / d, a[1] + ((b[1] - a[1]) * left) / d];
    left -= d;
  }
  return f.path[0] as Point;
};

/** Degrees clockwise from the top of the sheet, which is how people read a north arrow. */
export const toSheet = (planAngle: number) => (((90 - planAngle) % 360) + 360) % 360;
export const fromSheet = toSheet;
