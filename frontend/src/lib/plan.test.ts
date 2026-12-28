import { describe, expect, it } from "vitest";
import type { Exterior, Facade, Uabm, Wall } from "../api/types";
import { elevation, viewAngle } from "./elevation";
import { arcPoints, corners, facadeMiddle, fromSheet, nearestOnWall, toSheet } from "./plan";

const wall = (id: string, a: number[], b: number[]) => ({ wall_id: id, start_point: a, end_point: b, thickness: 0.23, arc: null }) as unknown as Wall;

describe("plan geometry", () => {
  it("reads a north arrow clockwise from the top of the sheet", () => {
    expect(toSheet(90)).toBe(0); // up
    expect(toSheet(0)).toBe(90); // to the right
    expect(toSheet(180)).toBe(270);
    for (const a of [0, 33, 90, 271.5]) expect(fromSheet(toSheet(a))).toBeCloseTo(a);
  });
  it("follows an arc across zero degrees", () => {
    const p = arcPoints({ center: [0, 0], radius: 2, start_angle: 350, end_angle: 20 } as never);
    expect(p[0][1]).toBeCloseTo(2 * Math.sin((-10 * Math.PI) / 180));
    expect(p.at(-1)![1]).toBeCloseTo(2 * Math.sin((20 * Math.PI) / 180));
    for (const q of p) expect(Math.hypot(...q)).toBeCloseTo(2);
  });
  it("finds the nearest point of a wall, never beyond its ends", () => {
    const w = wall("W", [0, 0], [4, 0]);
    expect(nearestOnWall(w, [1, 0.5])).toMatchObject({ point: [1, 0], gap: 0.5 });
    expect(nearestOnWall(w, [9, 0]).point).toEqual([4, 0]);
  });
  it("lists a shared corner once", () => {
    expect(corners([wall("A", [0, 0], [4, 0]), wall("B", [4, 0], [4, 3]), wall("C", [4.01, 3], [0, 0])])).toHaveLength(3);
  });
  it("puts the facade label halfway along a bent facade", () => {
    expect(facadeMiddle({ path: [[0, 0], [2, 0], [2, 4]], length: 6 } as unknown as Facade)).toEqual([2, 1]);
  });
});

/** A 6 x 4 m house. The south facade runs west to east with a window near its west end. */
function house(): Uabm {
  const known = (value: number) => ({ value });
  const facade = (id: string, path: number[][], outward: number, openings: string[] = []) => ({
    facade_id: id, floor_id: "G", path, outward_angle: outward, opening_ids: openings, is_courtyard: false, length: Math.hypot(path[1][0] - path[0][0], path[1][1] - path[0][1]),
  });
  return {
    orientation: { front_direction: 270 },
    vertical: { plinth_height: known(0.45), levels: [{ floor_id: "G", elevation: known(0.45), floor_to_floor: known(3) }] },
    floors: [{ floor_id: "G", level_index: 0, openings: [{ opening_id: "W1", opening_type: "WINDOW", center: [1, 0], width: 1, sill_height: known(0.9), head_height: known(2.1) }] }],
    facades: [facade("S", [[0, 0], [6, 0]], 270, ["W1"]), facade("E", [[6, 0], [6, 4]], 0), facade("N", [[6, 4], [0, 4]], 90), facade("W", [[0, 4], [0, 0]], 180)],
  } as unknown as Uabm;
}

describe("elevation sketch", () => {
  it("draws the tower in front of the house and leaves the gate out", () => {
    const outline = (x0: number, y0: number, x1: number, y1: number) => ({ exterior: [[x0, y0], [x1, y0], [x1, y1], [x0, y1]], holes: [] });
    const element = (id: string, type: string, group: string, plan: number[], z: number[]) => ({
      element_id: id, component_type: type, group, material_id: "M", cuts: [], blocks: [{ outline: outline(plan[0], plan[1], plan[2], plan[3]), z_bottom: z[0], z_top: z[1], points: [] }],
    });
    const design = {
      materials: [{ material_id: "M", base_color: "#123456" }], massing: [], plinth_height: 0.45, facade_treatments: [], opening_mappings: [], components: [], roofs: [],
      elements: [
        element("PANE", "GLAZING", "STAIR_TOWER", [1, -2, 2, -1.9], [1, 3]), element("TOWER", "STAIR_WALL", "STAIR_TOWER", [0, -2, 3, -1.8], [0, 6]),
        element("GATE", "GATE", "SETTING", [0, -6, 3, -5.9], [0, 1.5]),
      ],
    } as unknown as Exterior;
    const front = elevation(house(), "FRONT", design);
    const at = (id: string) => front.findIndex((s) => s.id === id);
    expect(at("GATE")).toBe(-1);
    expect(at("S")).toBeLessThan(at("TOWER"));
    expect(at("TOWER")).toBeLessThan(at("PANE"));
    expect(front[at("TOWER")].points.map((p) => p[1])).toContain(6);
    expect(elevation(house(), "RIGHT", design).some((s) => s.id === "PANE")).toBe(false); // seen from its edge
    const rear = elevation(house(), "REAR", design);
    expect(rear.findIndex((s) => s.id === "TOWER")).toBeLessThan(rear.findIndex((s) => s.id === "N")); // hidden by the house
  });
  it("turns with the front", () => {
    const u = house();
    expect(viewAngle(u, "FRONT")).toBe(270);
    expect(viewAngle(u, "RIGHT")).toBe(0); // seen from in front, east is on the right
    expect(viewAngle(u, "LEFT")).toBe(180);
  });
  it("shows a window on the side where a person in front sees it", () => {
    const shapes = elevation(house(), "FRONT");
    const w = shapes.find((s) => s.id === "W1")!;
    const f = shapes.find((s) => s.id === "S")!;
    const xs = (s: typeof w) => s.points.map((p) => p[0]);
    // West is on the left for somebody who looks north.
    expect(Math.min(...xs(w)) - Math.min(...xs(f))).toBeCloseTo(0.5);
    expect(Math.max(...xs(f)) - Math.min(...xs(f))).toBeCloseTo(6);
    const zs = w.points.map((p) => p[1]);
    expect(Math.min(...zs)).toBeCloseTo(1.35);
    expect(Math.max(...zs)).toBeCloseTo(2.55);
  });
  it("leaves out what cannot be seen from that side", () => {
    expect(elevation(house(), "REAR").some((s) => s.id === "W1" || s.id === "S")).toBe(false);
  });
  it("draws no opening whose height is unknown", () => {
    const u = house();
    u.floors[0].openings[0].head_height.value = null;
    expect(elevation(u, "FRONT").some((s) => s.id === "W1")).toBe(false);
  });
});
