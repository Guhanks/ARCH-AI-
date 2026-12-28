/** A flat, schematic elevation worked out from the building and a design. For comparing, not for measuring. */
import type { Exterior, Facade, Point, Uabm } from "../api/types";

export interface Shape {
  points: Point[]; // x to the right as the viewer sees it, z up
  fill: string;
  stroke: string;
  depth: number; // larger is nearer to the viewer
  kind: "wall" | "opening" | "part" | "roof";
  id: string;
}

export const SIDES = ["FRONT", "RIGHT", "REAR", "LEFT"] as const;
export type Side = (typeof SIDES)[number];

const rad = (d: number) => (d * Math.PI) / 180;

export function viewAngle(u: Uabm, side: Side): number {
  const front = u.orientation.front_direction ?? 270;
  return (front + { FRONT: 0, RIGHT: 90, REAR: 180, LEFT: 270 }[side]) % 360;
}

function along(f: Facade, at: number): Point {
  let left = Math.max(0, Math.min(at, f.length));
  for (let i = 1; i < f.path.length; i++) {
    const [a, b] = [f.path[i - 1], f.path[i]];
    const d = Math.hypot(b[0] - a[0], b[1] - a[1]);
    if (left <= d + 1e-9) return [a[0] + ((b[0] - a[0]) * left) / d, a[1] + ((b[1] - a[1]) * left) / d];
    left -= d;
  }
  return f.path.at(-1) as Point;
}

/** ``design`` is optional: without it only the confirmed building is drawn. */
export function elevation(u: Uabm, side: Side, design?: Exterior | null): Shape[] {
  const angle = rad(viewAngle(u, side));
  const n: Point = [Math.cos(angle), Math.sin(angle)];
  const right: Point = [-n[1], n[0]];
  const x = (p: readonly number[]) => p[0] * right[0] + p[1] * right[1];
  const near = (p: readonly number[]) => p[0] * n[0] + p[1] * n[1];
  const faces = (outward: number) => Math.cos(rad(outward) - angle) > 0.17;
  const color = (id: string | null | undefined, fallback: string) => design?.materials.find((m) => m.material_id === id)?.base_color ?? fallback;
  const out: Shape[] = [];
  const box = (a: number, b: number, z0: number, z1: number, depth: number, fill: string, kind: Shape["kind"], id: string, stroke = "#15222e") =>
    out.push({ points: [[a, z0], [b, z0], [b, z1], [a, z1]], fill, stroke, depth, kind, id });

  const levels = new Map(
    u.floors.map((f) => {
      const m = design?.massing.find((k) => k.floor_id === f.floor_id);
      const v = u.vertical.levels.find((l) => l.floor_id === f.floor_id);
      const z0 = m?.base_elevation ?? v?.elevation.value ?? f.level_index * 3;
      return [f.floor_id, [z0, m?.top_elevation ?? z0 + (v?.floor_to_floor.value ?? 3)] as const];
    }),
  );
  const visible = u.facades.filter((f) => !f.is_courtyard && faces(f.outward_angle));
  const plinth = design?.plinth_height ?? u.vertical.plinth_height.value ?? 0;
  const openings = new Map(u.floors.flatMap((f) => f.openings).map((o) => [o.opening_id, o]));

  for (const f of visible) {
    const [z0, z1] = levels.get(f.floor_id)!;
    const wall = design?.facade_treatments.find((t) => t.facade_id === f.facade_id)?.material_id;
    const lowest = z0 <= plinth + 0.01;
    for (let i = 1; i < f.path.length; i++) {
      const [a, b] = [f.path[i - 1], f.path[i]];
      const depth = (near(a) + near(b)) / 2;
      if (lowest && plinth > 0) box(x(a), x(b), 0, z0, depth - 0.01, "#b9bdbf", "wall", `${f.facade_id}-plinth`);
      box(x(a), x(b), z0, z1, depth, color(wall, "#ffffff"), "wall", f.facade_id);
    }
    for (const id of f.opening_ids) {
      const o = openings.get(id);
      const m = design?.opening_mappings.find((k) => k.source_opening_id === id);
      const sill = m?.sill_elevation ?? (o?.sill_height.value != null ? z0 + o.sill_height.value : null);
      const head = m?.head_elevation ?? (o?.head_height.value != null ? z0 + o.head_height.value : null);
      if (!o || sill == null || head == null) continue;
      const c = m?.center ?? o.center;
      const t: Point = [-Math.sin(rad(f.outward_angle)), Math.cos(rad(f.outward_angle))];
      const w = (m?.width ?? o.width) / 2;
      const [a, b] = [x([c[0] - t[0] * w, c[1] - t[1] * w]), x([c[0] + t[0] * w, c[1] + t[1] * w])];
      const door = o.opening_type === "DOOR";
      const fill = o.opening_type === "OPENING" ? "#5b666e" : door ? color("M-DOOR", "#8a6a4d") : "#a9c3d1";
      box(a, b, sill, head, near(c) + 0.3, fill, "opening", id, color(m?.frame_material_id, "#15222e"));
    }
  }
  if (!design) return out.sort((a, b) => a.depth - b.depth);

  for (const k of design.components) {
    const f = visible.find((v) => v.facade_id === k.facade_id);
    if (!f) continue;
    const [a, b] = [along(f, k.u_start), along(f, k.u_end)];
    const portal = k.component_type === "PORTAL";
    const depth = (near(a) + near(b)) / 2 + 0.4 + (portal ? 0 : k.projection / 10);
    const fill = color(k.material_id, "#999999");
    if (portal) {
      const [xa, xb] = [x(a), x(b)];
      const t = 0.15 * Math.sign(xb - xa);
      box(xa, xa + t, k.z_bottom, k.z_top, depth, fill, "part", k.component_id);
      box(xb - t, xb, k.z_bottom, k.z_top, depth, fill, "part", k.component_id);
      box(xa, xb, k.z_top - 0.15, k.z_top, depth, fill, "part", k.component_id);
    } else if (k.component_type === "SCREEN" && k.slat_spacing) {
      const [xa, xb] = [Math.min(x(a), x(b)), Math.max(x(a), x(b))];
      for (let s = xa; s < xb; s += k.slat_spacing * 2) box(s, Math.min(s + k.slat_spacing, xb), k.z_bottom, k.z_top, depth, fill, "part", k.component_id);
    } else box(x(a), x(b), k.z_bottom, k.z_top, depth, fill, "part", k.component_id);
  }
  for (const e of design.elements) {
    // The setting would hide the house. Lamps and hidden stairs say nothing in a sketch.
    if (e.group === "SETTING" || e.component_type === "LIGHT" || e.component_type === "STAIR") continue;
    const thin = e.component_type === "GLAZING" || e.component_type === "CLADDING";
    for (const b of e.blocks) {
      const plan: readonly (readonly number[])[] = b.outline?.exterior ?? b.points;
      const zs = b.outline ? [b.z_bottom!, b.z_top!] : b.points.map((p) => p[2]);
      const xs = plan.map(x);
      const ns = plan.map(near);
      const [a, c] = [Math.min(...xs), Math.max(...xs)];
      const facing = c - a >= Math.max(...ns) - Math.min(...ns);
      if (thin && !facing) continue;
      box(a, c, Math.min(...zs), Math.max(...zs), Math.max(...ns) + (e.component_type === "GLAZING" ? 0.4 : thin ? 0.2 : 0), color(e.material_id, "#999999"), "part", e.element_id);
    }
  }
  for (const r of design.roofs) {
    const top = r.base_elevation + r.thickness;
    for (const area of r.outline) {
      const ring = area.exterior;
      const turn = Math.sign(ring.reduce((s, p, i) => s + p[0] * ring[(i + 1) % ring.length][1] - ring[(i + 1) % ring.length][0] * p[1], 0));
      ring.forEach((a, i) => {
        const b = ring[(i + 1) % ring.length];
        const outward: Point = [(b[1] - a[1]) * turn, (a[0] - b[0]) * turn];
        const long = Math.hypot(...outward);
        const facing = (outward[0] * n[0] + outward[1] * n[1]) / (long || 1);
        if (facing < 0.17) return;
        const depth = (near(a) + near(b)) / 2 + 0.2;
        const over = r.overhang;
        const [xa, xb] = [Math.min(x(a), x(b)) - over, Math.max(x(a), x(b)) + over];
        box(xa, xb, r.base_elevation, top, depth, color(r.material_id, "#c8c8c8"), "roof", r.roof_id);
        if (r.roof_type === "FLAT") {
          if (r.parapet_height > 0) box(xa, xb, top, top + r.parapet_height, depth + 0.01, color(r.parapet_material_id ?? r.material_id, "#dddddd"), "roof", r.roof_id);
          return;
        }
        const slope = Math.tan(rad(r.pitch_degrees ?? 25));
        const deep = depthBehind(ring, a, b, outward, long);
        const gableEnd = r.roof_type === "GABLE" && (Math.abs(b[0] - a[0]) > Math.abs(b[1] - a[1])) !== !!r.ridge_along_x;
        const rise = slope * ((gableEnd ? xb - xa : deep + 2 * over) / 2);
        const inset = r.roof_type === "HIP" ? Math.min(rise / slope, (xb - xa) / 2) : gableEnd ? (xb - xa) / 2 : 0;
        out.push({
          points: [[xa, top], [xb, top], [xb - inset, top + rise], [xa + inset, top + rise]],
          fill: color(gableEnd ? r.parapet_material_id : r.material_id, "#9a5b45"), stroke: "#15222e", depth: depth - 0.02, kind: "roof", id: r.roof_id,
        });
      });
    }
  }
  return out.sort((a, b) => a.depth - b.depth);
}

/** How far the outline reaches behind one of its edges. */
function depthBehind(ring: readonly (readonly number[])[], a: readonly number[], b: readonly number[], outward: Point, long: number): number {
  const d: Point = [-outward[0] / long, -outward[1] / long];
  const m = [(a[0] + b[0]) / 2 + d[0] * 0.01, (a[1] + b[1]) / 2 + d[1] * 0.01];
  let best = Infinity;
  ring.forEach((p, i) => {
    const q = ring[(i + 1) % ring.length];
    const e = [q[0] - p[0], q[1] - p[1]];
    const det = d[0] * -e[1] + d[1] * e[0];
    if (Math.abs(det) < 1e-9) return;
    const w = [p[0] - m[0], p[1] - m[1]];
    const t = (w[0] * -e[1] + w[1] * e[0]) / det;
    const s = (d[0] * w[1] - d[1] * w[0]) / det;
    if (t > 0 && s >= 0 && s <= 1) best = Math.min(best, t);
  });
  return Number.isFinite(best) ? best : 6;
}
