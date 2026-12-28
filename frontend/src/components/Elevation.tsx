import { useMemo } from "react";
import type { Exterior, Uabm } from "../api/types";
import { elevation, type Side } from "../lib/elevation";

/** Schematic elevation. ``ghost`` draws the confirmed openings on top, to compare source and proposal. */
export function Elevation({ building, design, side = "FRONT", ghost, className }: { building: Uabm; design?: Exterior | null; side?: Side; ghost?: boolean; className?: string }) {
  const shapes = useMemo(() => elevation(building, side, design), [building, side, design]);
  const source = useMemo(() => (ghost ? elevation(building, side) : []), [building, side, ghost]);
  if (!shapes.length) return <p className="py-8 text-center text-sm text-soft">No facade on this side.</p>;
  const xs = shapes.flatMap((s) => s.points.map((p) => p[0]));
  const zs = shapes.flatMap((s) => s.points.map((p) => p[1]));
  const [x0, x1, z1] = [Math.min(...xs) - 0.8, Math.max(...xs) + 0.8, Math.max(...zs) + 0.5];
  const line = (x1 - x0) / 900;
  const draw = (points: readonly (readonly number[])[]) => points.map((p) => `${p[0]},${-p[1]}`).join(" ");
  return (
    <svg viewBox={`${x0} ${-z1} ${x1 - x0} ${z1 + 0.5}`} className={className} role="img" aria-label={`${side.toLowerCase()} elevation, schematic`} preserveAspectRatio="xMidYMax meet">
      {shapes.map((s, i) => <polygon key={i} points={draw(s.points)} fill={s.fill} stroke={s.stroke} strokeWidth={line * (s.kind === "wall" ? 1.6 : 1)} strokeLinejoin="round" />)}
      {source.filter((s) => s.kind === "opening").map((s, i) => (
        <polygon key={`g${i}`} points={draw(s.points)} fill="none" stroke="#c2352a" strokeWidth={line * 3} strokeDasharray={`${line * 9} ${line * 6}`} />
      ))}
      <line x1={x0} x2={x1} y1={0} y2={0} stroke="#15222e" strokeWidth={line * 3} />
    </svg>
  );
}
