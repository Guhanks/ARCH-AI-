import { DoorOpen, Move, MousePointer2, PenLine } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import { useCanEdit, useItem, useSend } from "../api/hooks";
import type { BuildingDetail, Edit, Floor, Issue, OpeningType, Point, Preview } from "../api/types";
import { BuildingScreen } from "../components/Building";
import { FloorPlanShapes } from "../components/Plan";
import { Mark, PlanCanvas, usePx } from "../components/PlanCanvas";
import { Badge, Button, cx, Facts, Field, Issues, Note, Panel, Problem, Select, Tick } from "../components/ui";
import { centreline, corners, distance, floorBounds, nearestOnWall, path } from "../lib/plan";
import { metres, plural, word } from "../lib/words";
import { Linework } from "./DrawingReview";

type Tool = "select" | "corner" | "wall" | "opening";
const TOOLS = [["select", "Select", MousePointer2], ["corner", "Move corner", Move], ["wall", "Add wall", PenLine], ["opening", "Add opening", DoorOpen]] as const;
const KINDS: [OpeningType, string][] = [["DOOR", "door"], ["WINDOW", "window"], ["VENTILATOR", "ventilator"], ["OPENING", "open gap"]];
/** Remarks a reviewer may accept after looking. Everything else has to be corrected. */
const ACCEPTABLE = new Set(["SCAN_NOT_REVIEWED", "UNMARKED_OPENING", "SYMBOL_WITHOUT_WALL", "WALLS_OUTSIDE_PLANS", "DISCONNECTED_WALLS", "UNLABELLED_SPACE", "ROOM_NOT_ENCLOSED", "INCONSISTENT_SCHEDULE", "FLOOR_ALIGNMENT_UNCONFIRMED"]);

export const Geometry = () => (
  <BuildingScreen title="Geometry" lead="Compare the rebuilt plan with your drawing. Select a wall, opening or room to correct it.">{(b) => <Editor b={b} />}</BuildingScreen>
);

function Editor({ b }: { b: BuildingDetail }) {
  const u = b.uabm;
  const floors = [...u.floors].sort((x, y) => x.level_index - y.level_index);
  const [floorId, setFloor] = useState(floors[0]?.floor_id);
  const floor = floors.find((f) => f.floor_id === floorId) ?? floors[0];
  const edit = useCanEdit() && b.status !== "SUPERSEDED";
  const [tool, setTool] = useState<Tool>("select");
  const [selected, setSelected] = useState<string | null>(null);
  const [marked, setMarked] = useState<Set<string>>(new Set());
  const [source, setSource] = useState(true);
  const [start, setStart] = useState<Point | null>(null);
  const [pointer, setPointer] = useState<Point | null>(null);
  const [drag, setDrag] = useState<{ from: Point; to: Point } | null>(null);
  const [kind, setKind] = useState<OpeningType>("WINDOW");
  const send = useSend((edits: Edit[]) => api.post<BuildingDetail>(`/buildings/${b.id}/edits`, { edits }));
  const preview = useItem<Preview>(source && floor?.source_drawing_id ? `/drawings/${floor.source_drawing_id}/preview` : null);
  useEffect(() => { setStart(null); setDrag(null); }, [tool, floorId]);
  useEffect(() => {
    const stop = (e: KeyboardEvent) => { if (e.key === "Escape") { setStart(null); setDrag(null); setSelected(null); setTool("select"); } };
    addEventListener("keydown", stop);
    return () => removeEventListener("keydown", stop);
  }, []);
  const ends = useMemo(() => (floor ? corners(floor.walls) : []), [floor]);
  const box = useMemo(() => floorBounds(u, floor.floor_id), [u, floor]);
  if (!floor) return <Note tone="bad" title="No floor was found in the drawings." />;

  const reach = (box[2] - box[0]) * 0.012;
  /** Snap to a corner, else line up with one, else round to 5 mm. */
  const snap = (p: Point): Point => {
    const near = ends.find((q) => distance(p, q) < reach);
    if (near) return near;
    const x = ends.find((q) => Math.abs(q[0] - p[0]) < reach)?.[0];
    const y = ends.find((q) => Math.abs(q[1] - p[1]) < reach)?.[1];
    const r = (v: number) => Math.round(v * 200) / 200;
    return [x ?? r(p[0]), y ?? r(p[1])];
  };
  const point = (p: Point) => {
    if (!edit) return;
    if (tool === "wall") {
      const q = snap(p);
      if (!start) return setStart(q);
      const thickness = floor.walls.find((w) => w.wall_id === selected)?.thickness ?? common(floor);
      send.mutate([{ op: "ADD_WALL", floor_id: floor.floor_id, start, end: q, thickness }]);
      setStart(null);
    } else if (tool === "opening") {
      const hit = floor.walls.map((w) => ({ w, ...nearestOnWall(w, p) })).sort((x, y) => x.gap - y.gap)[0];
      if (hit && hit.gap < Math.max(hit.w.thickness, reach * 2)) send.mutate([{ op: "ADD_OPENING", wall_id: hit.w.wall_id, center: hit.point, width: kind === "DOOR" ? 0.9 : 1.2, opening_type: kind }]);
    } else if (tool === "select") setSelected(null);
  };
  const show = (i: Issue) => {
    const ids = new Set(i.element_ids);
    const f = floors.find((x) => [...x.walls.map((w) => w.wall_id), ...x.openings.map((o) => o.opening_id), ...x.rooms.map((r) => r.room_id), x.floor_id].some((id) => ids.has(id)));
    if (f) setFloor(f.floor_id);
    setMarked(ids);
  };
  const accept = (i: Issue) => edit && ACCEPTABLE.has(i.code) && i.needs_user && (
    <Button small busy={send.isPending} onClick={() => send.mutate([{ op: "CONFIRM_ISSUE", code: i.code, element_ids: i.element_ids }])}>Accept</Button>
  );
  const t = floor.transform;
  return (
    <div className="grid items-start gap-4 xl:grid-cols-[1fr_370px]">
      <div className="space-y-3 xl:sticky xl:top-4">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <div className="flex max-w-full overflow-x-auto rounded border border-line bg-sheet p-0.5 whitespace-nowrap" role="tablist" aria-label="Floors">
            {floors.map((f) => <button key={f.floor_id} type="button" role="tab" aria-selected={f === floor} onClick={() => { setFloor(f.floor_id); setSelected(null); }} className={cx("rounded px-3 py-1.5", f === floor ? "bg-blue-wash font-medium text-blue-dark" : "hover:bg-desk")}>{f.name}</button>)}
          </div>
          {edit && (
            <div className="flex max-w-full overflow-x-auto rounded border border-line bg-sheet p-0.5 whitespace-nowrap" role="toolbar" aria-label="Tools">
              {TOOLS.map(([id, name, Icon]) => <button key={id} type="button" aria-pressed={tool === id} onClick={() => setTool(id)} className={cx("flex items-center gap-1.5 rounded px-2.5 py-1.5", tool === id ? "bg-blue-wash font-medium text-blue-dark" : "hover:bg-desk")}><Icon size={16} aria-hidden className="shrink-0" />{name}</button>)}
            </div>
          )}
          {tool === "opening" && <Select hideLabel label="Kind of opening" value={kind} onChange={(e) => setKind(e.target.value as OpeningType)} options={["WINDOW", "DOOR", "VENTILATOR", "OPENING"].map((k) => ({ value: k, label: word(k) }))} />}
          <Tick label="Show my drawing" checked={source} onChange={(e) => setSource(e.target.checked)} />
        </div>
        <PlanCanvas box={box} label={`${floor.name}, rebuilt plan`} onPoint={point} onMove={(p) => { if (drag) setDrag({ ...drag, to: snap(p) }); else if (tool === "wall") setPointer(snap(p)); }}
          cursor={tool === "select" ? "grab" : "crosshair"} className="h-[60vh] min-h-[420px] xl:h-[calc(100vh-230px)]">
          <FloorPlanShapes floor={floor} selected={selected} highlight={marked} onPick={tool === "select" ? setSelected : undefined} />
          {source && preview.data && t && <g transform={`matrix(${t.scale} 0 0 ${t.scale} ${-t.origin[0] * t.scale} ${-t.origin[1] * t.scale})`}><Linework p={preview.data} faint /></g>}
          <Lengths floor={floor} selected={selected} />
          {tool === "corner" && <Handles points={ends} drag={drag} onGrab={(from) => setDrag({ from, to: from })} onDrop={() => { if (drag && distance(drag.from, drag.to) > 0.001) send.mutate([{ op: "MOVE_CORNER", floor_id: floor.floor_id, at: drag.from, to: drag.to }]); setDrag(null); }} />}
          {tool === "wall" && start && pointer && <Draft a={start} b={pointer} />}
        </PlanCanvas>
        <p className="text-sm text-soft">
          {tool === "select" ? "Your drawing is shown in amber over the rebuilt plan. Rings mark openings that were hard to recognise." : tool === "corner" ? "Drag a corner. All walls that meet there move with it." : tool === "wall" ? "Click where the wall starts, then where it ends. Escape cancels." : "Click on a wall to place the opening. Its size can be changed afterwards."}
        </p>
      </div>
      <div className="space-y-4">
        <Problem error={send.error} />
        {b.status === "APPROVED" && edit && <Note title="This version is approved">A correction starts a new draft. Designs made for this version stay as they are.</Note>}
        <Selected key={`${selected}-${b.updated_at}`} floor={floor} id={selected} edit={edit} busy={send.isPending} send={(e) => { send.mutate([e]); if (e.op.startsWith("DELETE")) setSelected(null); }} />
        {u.issues.length > 0 && <Panel title="Remarks" side={marked.size > 0 && <Button small tone="quiet" onClick={() => setMarked(new Set())}>Clear marks</Button>}><Issues items={[...u.issues].sort((x, y) => Number(!!x.resolved_by) - Number(!!y.resolved_by))} onPick={show} actions={accept} /></Panel>}
        <Panel title="What was recognised">
          <Facts items={[
            ["Shape", word(u.building.shape)], ["Complexity", word(u.building.complexity)], ["Floors", u.floors.length], ["Wings", u.building.wing_count ?? "–"],
            ["On this floor", [plural(floor.walls.length, "wall"), ...KINDS.map(([kind, one]) => [floor.openings.filter((o) => o.opening_type === kind).length, one] as const).filter(([n]) => n > 0).map(([n, one]) => plural(n, one)), plural(floor.rooms.length, "room")].join(", ")],
            ["Main entrance", u.reasoning.main_entrance_id ?? "Not found"], ...(u.building.features.length ? [["Features", u.building.features.map((f) => word(f)).join(", ")] as [string, string]] : []),
          ]} />
        </Panel>
      </div>
    </div>
  );
}

const common = (f: Floor) => [...f.walls].map((w) => w.thickness).sort((a, b) => a - b)[Math.floor(f.walls.length / 2)] ?? 0.23;

function Selected({ floor, id, edit, busy, send }: { floor: Floor; id: string | null; edit: boolean; busy: boolean; send: (e: Edit) => void }) {
  const wall = floor.walls.find((w) => w.wall_id === id);
  const opening = floor.openings.find((o) => o.opening_id === id);
  const room = floor.rooms.find((r) => r.room_id === id);
  const space = floor.voids.find((v) => v.void_id === id);
  const [thickness, setThickness] = useState(wall ? String(Math.round(wall.thickness * 1000)) : "");
  const [width, setWidth] = useState(opening ? opening.width.toFixed(3) : "");
  const [name, setName] = useState(room?.label ?? space?.label ?? "");
  if (!wall && !opening && !room && !space) return null;
  const from = (p: { origin_type: string; confidence: number | null; note: string | null }): [string, React.ReactNode][] => [["Source", `${word(p.origin_type)}${p.note ? `, ${p.note}` : ""}`], ...(p.confidence != null ? [["Recognised with", <span className="num" key="c">{Math.round(p.confidence * 100)}%</span>] as [string, React.ReactNode]] : [])];
  return (
    <Panel title={id} side={<Badge state={null}>{wall ? `${word(wall.wall_type)} wall` : opening ? word(opening.opening_type) : room ? "Room" : "Open space"}</Badge>}>
      <div className="space-y-4">
        {wall && <>
          <Facts items={[["Length", <span className="num" key="l">{metres(length(wall))}</span>], ...from(wall.provenance)]} />
          {edit && <form className="flex items-end gap-2" onSubmit={(e) => { e.preventDefault(); send({ op: "UPDATE_WALL", wall_id: wall.wall_id, thickness: Number(thickness) / 1000 }); }}>
            <Field label="Thickness" type="number" step="1" min="30" unit="mm" value={thickness} onChange={(e) => setThickness(e.target.value)} className="flex-1" /><Button type="submit" busy={busy}>Set</Button>
          </form>}
          {edit && <Button tone="danger" disabled={busy} onClick={() => send({ op: "DELETE_WALL", wall_id: wall.wall_id })}>Delete wall</Button>}
        </>}
        {opening && <>
          <Facts items={[["Mark", opening.tag ?? "–"], ["Sill", <span className="num" key="s">{metres(opening.sill_height.value)}</span>], ["Head", <span className="num" key="h">{metres(opening.head_height.value)}</span>], ...from(opening.provenance)]} />
          {edit && <>
            <Select label="Type" value={opening.opening_type} onChange={(e) => send({ op: "UPDATE_OPENING", opening_id: opening.opening_id, opening_type: e.target.value as OpeningType })} options={["WINDOW", "DOOR", "VENTILATOR", "OPENING"].map((k) => ({ value: k, label: k === "OPENING" ? "Open gap" : word(k) }))} />
            <form className="flex items-end gap-2" onSubmit={(e) => { e.preventDefault(); send({ op: "UPDATE_OPENING", opening_id: opening.opening_id, width: Number(width) }); }}>
              <Field label="Width" type="number" step="0.001" min="0.2" unit="m" value={width} onChange={(e) => setWidth(e.target.value)} className="flex-1" /><Button type="submit" busy={busy}>Set</Button>
            </form>
            <Button tone="danger" disabled={busy} onClick={() => send({ op: "DELETE_OPENING", opening_id: opening.opening_id })}>Delete opening</Button>
          </>}
        </>}
        {(room || space) && <>
          {room && <Facts items={[["Area", <span className="num" key="a">{room.area.toFixed(2)} m²</span>], ...from(room.provenance)]} />}
          {edit && <>
            <form className="flex items-end gap-2" onSubmit={(e) => { e.preventDefault(); send({ op: "LABEL_SPACE", space_id: id!, label: name }); }}>
              <Field label="Name" value={name} onChange={(e) => setName(e.target.value)} maxLength={60} required className="flex-1" /><Button type="submit" busy={busy}>Set</Button>
            </form>
            {room && <div className="flex flex-wrap gap-2">
              <Button disabled={busy} onClick={() => send({ op: "MARK_VOID", room_id: room.room_id, open_to_sky: true })}>Open to the sky</Button>
              <Button disabled={busy} onClick={() => send({ op: "MARK_VOID", room_id: room.room_id, open_to_sky: false })}>Double height</Button>
            </div>}
          </>}
        </>}
      </div>
    </Panel>
  );
}

const length = (w: Floor["walls"][number]) => centreline(w).reduce((s, p, i, all) => (i ? s + distance(p, all[i - 1]) : 0), 0);

function Lengths({ floor, selected }: { floor: Floor; selected: string | null }) {
  const w = floor.walls.find((x) => x.wall_id === selected);
  if (!w) return null;
  const line = centreline(w);
  return <Mark at={line[Math.floor(line.length / 2)].map((v, i) => (line.length === 2 ? (v + line[0][i]) / 2 : v)) as Point} dy={-16} color="#12507a" bold>{metres(length(w))}</Mark>;
}

function Handles({ points, drag, onGrab, onDrop }: { points: Point[]; drag: { from: Point; to: Point } | null; onGrab: (p: Point) => void; onDrop: () => void }) {
  const px = usePx();
  return (
    <g>
      {drag && <path d={path([drag.from, drag.to])} stroke="#1b74ad" strokeWidth={2} strokeDasharray="5 4" vectorEffect="non-scaling-stroke" />}
      {points.map((p) => {
        const at = drag && distance(drag.from, p) < 0.001 ? drag.to : p;
        return (
          <circle key={`${p[0]},${p[1]}`} cx={at[0]} cy={at[1]} r={7 * px} fill="#fff" stroke="#1b74ad" strokeWidth={2.5} vectorEffect="non-scaling-stroke" className="cursor-move"
            onPointerDown={(e) => { e.stopPropagation(); e.currentTarget.setPointerCapture(e.pointerId); onGrab(p); }} onPointerUp={(e) => { e.stopPropagation(); onDrop(); }} />
        );
      })}
    </g>
  );
}

function Draft({ a, b }: { a: Point; b: Point }) {
  return (
    <g className="pointer-events-none">
      <path d={path([a, b])} stroke="#1b74ad" strokeWidth={3} vectorEffect="non-scaling-stroke" />
      <Mark at={[(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]} dy={-14} color="#12507a" bold>{metres(distance(a, b))}</Mark>
    </g>
  );
}
