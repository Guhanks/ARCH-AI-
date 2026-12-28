import { useMemo, useRef, useState } from "react";
import { api } from "../api/client";
import { useCanEdit, useSend } from "../api/hooks";
import type { BuildingDetail, Facade, Point } from "../api/types";
import { BuildingScreen } from "../components/Building";
import { FloorPlanShapes } from "../components/Plan";
import { Mark, PlanCanvas, usePx } from "../components/PlanCanvas";
import { Badge, Button, Facts, Field, Issues, Note, Panel, Problem, Select } from "../components/ui";
import { facadeMiddle, floorBounds, fromSheet, path, toSheet } from "../lib/plan";
import { word } from "../lib/words";

export const Orientation = () => (
  <BuildingScreen title="Orientation" lead="Set where north is and which side faces the visitor. The top of the sheet is never assumed to be north.">{(b) => <Turn key={b.id} b={b} />}</BuildingScreen>
);

function Turn({ b }: { b: BuildingDetail }) {
  const u = b.uabm;
  const o = u.orientation;
  const edit = useCanEdit() && b.status !== "SUPERSEDED";
  const ground = useMemo(() => u.floors.find((f) => f.level_index === 0) ?? u.floors[0], [u]);
  const facades = u.facades.filter((f) => f.floor_id === ground.floor_id && !f.is_courtyard);
  const stated = o.assumptions.some((a) => a.assumption_id === "A-NORTH");
  const [north, setNorth] = useState<number | null>(o.north_angle);
  const [road, setRoad] = useState<Point[] | null>(null);
  const send = useSend((body: object) => api.patch<BuildingDetail>(`/orientation/${b.id}/confirm`, body));
  const base = floorBounds(u, ground.floor_id);
  const room = Math.max(base[2] - base[0], base[3] - base[1]) * 0.24;
  const box: [number, number, number, number] = [base[0] - room, base[1] - room, base[2] + room, base[3] + room];
  const known = o.north_angle != null && o.status !== "CONFLICTED";
  const changed = north != null && (north !== o.north_angle || o.status !== "CONFIRMED");
  return (
    <div className="grid items-start gap-4 xl:grid-cols-[1fr_390px]">
      <div>
        <PlanCanvas box={box} label="Ground floor with its facades" className="h-[60vh] min-h-[420px] xl:h-[calc(100vh-190px)]" cursor={road ? "crosshair" : "grab"} onPoint={(p) => road && setRoad([...road, p])}>
          <FloorPlanShapes floor={ground} quiet />
          {facades.map((f) => <FacadeLine key={f.facade_id} f={f} front={f.side === "FRONT"} main={f.facade_id === o.front_facade_id} onPick={edit && !road ? () => send.mutate({ front_facade_id: f.facade_id }) : undefined} />)}
          {(road ?? (o.road_boundary as Point[] | null)) && <Road points={(road ?? o.road_boundary) as Point[]} />}
        </PlanCanvas>
        <p className="mt-2 text-sm text-soft">Click the facade that faces the road or the visitor to make it the front.</p>
      </div>
      <div className="space-y-4">
        <Problem error={send.error} />
        {o.status === "CONFLICTED" && <Note tone="warn" title="The north arrows in the drawing disagree">Set the right direction yourself.</Note>}
        <Panel title="North" side={<Badge state={stated && !known ? null : o.status}>{stated && !known ? "Stated as not known" : o.status === "DERIVED" ? "Read from the drawing" : word(o.status)}</Badge>}>
          <Dial angle={north} onTurn={edit ? setNorth : undefined} />
          <div className="mt-4 flex items-end gap-2">
            <Field label="Degrees clockwise from the top of the sheet" type="number" min="0" max="359.9" step="0.1" unit="°" className="flex-1" disabled={!edit} value={north == null ? "" : String(Math.round(toSheet(north) * 10) / 10)}
              onChange={(e) => setNorth(e.target.value === "" ? null : fromSheet(Number(e.target.value)))} />
          </div>
          {edit && <div className="mt-3 flex flex-wrap gap-2">
            <Button tone="main" disabled={!changed} busy={send.isPending} onClick={() => send.mutate({ north_angle: north })}>Confirm north</Button>
            <Button disabled={stated && !known} onClick={() => { setNorth(null); send.mutate({ north_unknown: true }); }}>I do not know</Button>
          </div>}
          {stated && !known && <p className="mt-3 text-sm text-soft">No sun or compass based decision will be made, and renders use a neutral light.</p>}
          {o.evidence_refs.length > 0 && <ul className="mt-3 list-disc pl-5 text-sm text-soft">{o.evidence_refs.slice(-4).map((e, i) => <li key={i}>{e.description}</li>)}</ul>}
        </Panel>
        <Panel title="Front" side={<Badge state={o.front_status} />}>
          {edit && <Select className="mb-3" label="Main facade" value={o.front_facade_id ?? ""} onChange={(e) => e.target.value && send.mutate({ front_facade_id: e.target.value })}
            options={[{ value: "", label: "Click it in the plan, or choose here" }, ...facades.map((f) => ({ value: f.facade_id, label: `${f.facade_id}, ${f.length.toFixed(1)} m${f.compass ? `, ${word(f.compass).toLowerCase()}` : ""}` }))]} />}
          {b.front_hint && edit && <Note title={`${b.front_hint.facade_id} looks like the front`} className="mb-3"><p>{`The plan shows ${listed(b.front_hint.reasons)} there.`}</p><Button small tone="main" className="mt-2" busy={send.isPending} onClick={() => send.mutate({ front_facade_id: b.front_hint!.facade_id })}>Yes, this is the front</Button></Note>}
          {o.front_direction == null ? <p className="text-warn">Not set yet.</p> : (
            <Facts items={[...(edit ? [] : [["Main facade", o.front_facade_id ?? "–"] as [string, string]]), ["Faces", known ? word(u.facades.find((f) => f.facade_id === o.front_facade_id)?.compass) : `${Math.round(toSheet(o.front_direction))}° on the sheet`]]} />
          )}
        </Panel>
        {edit && <Panel title="Road">
          <p className="mb-3 text-soft">Optional. Draw the edge of the road to keep it with the project.</p>
          {!road ? <Button onClick={() => setRoad([])}>{o.road_boundary ? "Draw again" : "Draw the road edge"}</Button> : (
            <div className="flex gap-2"><Button tone="main" disabled={road.length < 2} busy={send.isPending} onClick={() => send.mutate({ road_boundary: road }, { onSuccess: () => setRoad(null) })}>Save road</Button><Button onClick={() => setRoad(null)}>Cancel</Button></div>
          )}
        </Panel>}
        {b.blockers.length > 0 && <Panel title="Still open"><Issues items={b.blockers} /></Panel>}
      </div>
    </div>
  );
}

const listed = (x: string[]) => (x.length > 1 ? `${x.slice(0, -1).join(", ")} and ${x.at(-1)}` : x[0]);

function FacadeLine({ f, front, main, onPick }: { f: Facade; front: boolean; main: boolean; onPick?: () => void }) {
  const px = usePx();
  const m = facadeMiddle(f);
  const a = (f.outward_angle * Math.PI) / 180;
  const out = (d: number): Point => [m[0] + Math.cos(a) * d * px, m[1] + Math.sin(a) * d * px];
  const color = main ? "#c2352a" : front ? "#d98a00" : "#1b74ad";
  const d = path(f.path);
  return (
    <g className={onPick ? "group cursor-pointer" : ""} onPointerUp={onPick} role={onPick ? "button" : undefined} aria-label={onPick && `Make ${f.facade_id} the front`}>
      <path d={d} fill="none" stroke={color} strokeWidth={main ? 6 : 4} strokeOpacity={main || front ? 1 : 0.45} vectorEffect="non-scaling-stroke" className="group-hover:[stroke-opacity:1]" />
      <path d={d} fill="none" stroke="transparent" strokeWidth={22} vectorEffect="non-scaling-stroke" />
      {f.length / px > 40 && <>
        <path d={path([out(8), out(30)])} stroke={color} strokeWidth={2} vectorEffect="non-scaling-stroke" />
        <path d={path([[out(36)[0], out(36)[1]], [out(27)[0] - Math.sin(a) * 5 * px, out(27)[1] + Math.cos(a) * 5 * px], [out(27)[0] + Math.sin(a) * 5 * px, out(27)[1] - Math.cos(a) * 5 * px]], true)} fill={color} />
        <Mark at={out(48 + 22 * Math.abs(Math.cos(a)))} color={main ? "#a62b22" : "#55646f"} bold={main}>{[main ? "Front" : f.side ? word(f.side) : "", f.compass].filter(Boolean).join(", ")}</Mark>
      </>}
    </g>
  );
}

function Road({ points }: { points: Point[] }) {
  return (
    <g className="pointer-events-none">
      <path d={path(points)} fill="none" stroke="#4f7f36" strokeWidth={4} strokeDasharray="14 8" vectorEffect="non-scaling-stroke" />
      {points.length > 1 && <Mark at={[(points[0][0] + points[1][0]) / 2, (points[0][1] + points[1][1]) / 2]} dy={16} color="#39622c" bold>Road</Mark>}
    </g>
  );
}

/** Compass on a sheet of paper. Drag it, or use the arrow keys. */
function Dial({ angle, onTurn }: { angle: number | null; onTurn?: (planAngle: number) => void }) {
  const ref = useRef<SVGSVGElement>(null);
  const turn = (e: React.PointerEvent) => {
    if (!onTurn || !e.buttons) return;
    const r = ref.current!.getBoundingClientRect();
    const a = (Math.atan2(r.top + r.height / 2 - e.clientY, e.clientX - r.left - r.width / 2) * 180) / Math.PI;
    onTurn((Math.round(a) + 360) % 360);
  };
  const sheet = angle == null ? null : toSheet(angle);
  return (
    <svg ref={ref} viewBox="-100 -100 200 200" className="mx-auto w-52 touch-none" role="slider" tabIndex={onTurn ? 0 : -1} aria-label="North direction" aria-valuemin={0} aria-valuemax={359} aria-valuenow={Math.round(sheet ?? 0)} aria-valuetext={sheet == null ? "not set" : `${Math.round(sheet)} degrees clockwise from the top of the sheet`}
      style={{ cursor: onTurn ? "grab" : "default" }} onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); turn(e); }} onPointerMove={turn}
      onKeyDown={(e) => { const s = { ArrowRight: -1, ArrowUp: -1, ArrowLeft: 1, ArrowDown: 1 }[e.key]; if (s && onTurn) { e.preventDefault(); onTurn(((angle ?? 90) + s + 360) % 360); } }}>
      <circle r="92" fill="#fff" stroke="#d5dce1" />
      {Array.from({ length: 36 }, (_, i) => <line key={i} y1={-92} y2={i % 9 ? -86 : -80} stroke="#55646f" strokeWidth={i % 9 ? 1 : 2} transform={`rotate(${i * 10})`} />)}
      {sheet == null ? <text textAnchor="middle" dominantBaseline="middle" fontSize="13" fill="#55646f">Drag to set north</text> : (
        <g transform={`rotate(${sheet})`}><path d="M0 -50L14 12L0 2Z" fill="#c2352a" /><path d="M0 -50L-14 12L0 2Z" fill="#e0776d" /><path d="M0 62L9 8L0 14L-9 8Z" fill="#b9c2c8" /><g transform={`translate(0 -64) rotate(${-sheet})`}><text textAnchor="middle" dominantBaseline="central" fontSize="19" fontWeight="600" fill="#a62b22">N</text></g></g>
      )}
    </svg>
  );
}
