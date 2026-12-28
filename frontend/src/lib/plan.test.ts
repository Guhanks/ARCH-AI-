import { describe, expect, it } from "vitest";
import type { Facade, Uabm, Wall } from "../api/types";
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
