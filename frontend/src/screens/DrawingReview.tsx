import { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { api } from "../api/client";
import { useCanEdit, useDrawings, useItem, useJobOf, useJobs, useProjectId, useSend } from "../api/hooks";
import type { Confirmation, DrawingDetail, DrawingType, DrawingView, Job, LayerRole, Point, Preview } from "../api/types";
import { Mark, PlanCanvas, usePx } from "../components/PlanCanvas";
import { Before, JobState } from "../components/Shell";
import { Badge, Button, Field, Issues, Loading, Panel, Problem, Screen, Select } from "../components/ui";
import { type Box, distance, path } from "../lib/plan";
import { floorName, plural, word } from "../lib/words";

export const ROLE_COLOR: Record<string, string> = {
  WALL: "#15222e", DOOR: "#b5611a", WINDOW: "#1b74ad", COLUMN: "#7a3f8f", STAIR: "#23807c", NORTH: "#c2352a", SITE: "#4f7f36", ROAD: "#4f7f36",
  VOID: "#a78100", DIMENSION: "#9aa7b0", TEXT: "#7b8993", GRID: "#c3ccd2", FURNITURE: "#b9c2c8", HATCH: "#c3ccd2", IGNORE: "#dbe1e5", UNKNOWN: "#a9b4bc",
};
const ROLES = Object.keys(ROLE_COLOR) as LayerRole[];
const TYPES: DrawingType[] = ["FLOOR_PLAN", "SITE_PLAN", "ROOF_PLAN", "SECTION", "ELEVATION", "SCHEDULE", "DETAIL", "UNKNOWN"];
const UNITS = [["Millimetres", 0.001], ["Centimetres", 0.01], ["Metres", 1], ["Inches", 0.0254], ["Feet", 0.3048]] as const;

export function DrawingReview() {
  const [params, setParams] = useSearchParams();
  const project = useProjectId();
  const go = useNavigate();
  const edit = useCanEdit();
  const drawings = useDrawings();
  useJobs();
  const job = useJobOf("building");
  const list = (drawings.data ?? []).filter((d) => d.included && d.status !== "FAILED");
  const id = params.get("d") ?? list.find((d) => d.status === "NEEDS_REVIEW")?.id ?? list[0]?.id;
  const detail = useItem<DrawingDetail>(id && `/drawings/${id}`);
  const start = useSend(() => api.post<Job>(`/projects/${project}/reconstruct`), () => go("../geometry"));
  if (drawings.isPending) return <Screen title="Drawing review"><Loading /></Screen>;
  if (!list.length) return <Screen title="Drawing review"><Before title="Upload a drawing first" to="drawings" action="Go to drawings">The review shows what was recognised in each drawing.</Before></Screen>;
  const all = list.every((d) => d.status === "CONFIRMED");
  return (
    <Screen title="Drawing review" lead="Check what was recognised. Nothing is used until you confirm it.">
      <div className="space-y-4">
        <Problem error={start.error} />
        {job?.waiting_for === "drawing_review" && <Panel title="The plan could not be rebuilt yet"><Issues items={job.issues} /></Panel>}
        <JobState job={job?.status === "FAILED" ? job : undefined} />
        {list.length > 1 && (
          <div className="flex flex-wrap gap-2" role="tablist" aria-label="Drawings">
            {list.map((d) => (
              <button key={d.id} type="button" role="tab" aria-selected={d.id === id} onClick={() => setParams({ d: d.id })} className={`flex items-center gap-2 rounded border px-3 py-1.5 ${d.id === id ? "border-blue bg-sheet font-medium" : "border-line hover:border-soft"}`}>
                {d.title}<Badge state={d.status} />
              </button>
            ))}
          </div>
        )}
        <Problem error={detail.error} />
        {detail.data?.analysis ? (
          <Review key={detail.data.id} d={detail.data} edit={edit} onConfirmed={() => setParams({}, { replace: true })}
            next={all && <Button tone="main" className="w-full" busy={start.isPending} onClick={() => start.mutate(undefined)}>Rebuild the plan</Button>} />
        ) : <Loading>Reading the drawing</Loading>}
      </div>
    </Screen>
  );
}

/** The confirmation as a form: what was confirmed before, else what was detected. */
function initial(d: DrawingDetail): Confirmation {
  const a = d.analysis!;
  const known = new Map((d.confirmation.views ?? []).map((v) => [v.view_id, v]));
  return {
    layer_roles: { ...(d.confirmation.layer_roles ?? {}) },
    calibration: d.confirmation.calibration ?? null,
    metres_per_unit: d.confirmation.metres_per_unit ?? (d.confirmation.calibration ? null : (a.scale.metres_per_unit ?? null)),
    views: a.views.map((v) => known.get(v.view_id) ?? { view_id: v.view_id, drawing_type: v.drawing_type, floor_index: v.floor_index ?? null, floor_name: null, align_from: null }),
  };
}

function Review({ d, edit, next, onConfirmed }: { d: DrawingDetail; edit: boolean; next: React.ReactNode; onConfirmed: () => void }) {
  const a = d.analysis!;
  const preview = useItem<Preview>(`/drawings/${d.id}/preview`);
  const [form, setForm] = useState<Confirmation>(() => initial(d));
  const [measure, setMeasure] = useState<Point[] | null>(null);
  const [length, setLength] = useState("");
  const [focus, setFocus] = useState<string | null>(null);
  const [aligning, setAligning] = useState<string | null>(null);
  // New layer roles can change which views exist, so the form follows the server's answer.
  useEffect(() => setForm(initial(d)), [d]);
  const save = useSend((body: Confirmation) => api.patch<DrawingDetail>(`/drawings/${d.id}/confirm`, body), (out) => out.status === "CONFIRMED" && onConfirmed());

  const role = (name: string): LayerRole => form.layer_roles?.[name] ?? a.layers.find((l) => l.name === name)?.suggested_role ?? "UNKNOWN";
  const perUnit = form.calibration ? form.calibration.distance_m / distance(form.calibration.p0, form.calibration.p1) : (form.metres_per_unit ?? null);
  const box = useMemo<Box>(() => {
    const v = focus ? a.views.filter((x) => x.view_id === focus) : a.views;
    if (!v.length) return extent(preview.data);
    return [Math.min(...v.map((x) => x.bounds[0])), Math.min(...v.map((x) => x.bounds[1])), Math.max(...v.map((x) => x.bounds[2])), Math.max(...v.map((x) => x.bounds[3]))];
  }, [a.views, focus, preview.data]);
  const changeView = (id: string, change: Partial<NonNullable<Confirmation["views"]>[number]>) =>
    setForm({ ...form, views: form.views!.map((v) => (v.view_id === id ? { ...v, ...change } : v)) });
  const guessed = a.layers.filter((l) => l.suggested_role === "WALL" && l.confidence! < 0.6 && !form.layer_roles?.[l.name]);
  const acceptWalls = () => setForm({ ...form, layer_roles: { ...form.layer_roles, ...Object.fromEntries(guessed.map((l) => [l.name, "WALL" as LayerRole])) } });
  // The open points ask for these for as long as they are unanswered, so the remarks do not repeat them.
  const asked = ["SCALE_UNKNOWN", "SCALE_UNCONFIRMED", "WALL_LAYER_UNKNOWN", ...d.open_points.map((i) => i.code), ...(d.status === "CONFIRMED" ? ["VIEW_UNCONFIRMED"] : [])];
  const remarks = a.issues!.filter((i) => !asked.includes(i.code));
  const dirty = JSON.stringify(form) !== JSON.stringify(initial(d));
  const plans = form.views!.filter((v) => v.drawing_type === "FLOOR_PLAN").length;
  const suggestions = [...(a.scale.evidence ?? []), ...(a.scale.suggestions ?? [])];

  return (
    <div className="grid items-start gap-4 xl:grid-cols-[1fr_390px]">
      <div className="xl:sticky xl:top-4">
        {preview.data ? (
          <PlanCanvas box={box} label="Source drawing with recognised layers" cursor={measure || aligning ? "crosshair" : "grab"} className="h-[60vh] min-h-[420px] xl:h-[calc(100vh-180px)]"
            onPoint={(p) => {
              const q = snap(p, preview.data);
              if (measure) setMeasure(measure.length === 2 ? [q] : [...measure, q]);
              else if (aligning) { changeView(aligning, { align_from: q }); setAligning(null); }
            }}>
            <Linework p={preview.data} role={role} />
            {a.views.map((v) => <Frame key={v.view_id} v={v} chosen={form.views!.find((x) => x.view_id === v.view_id)?.drawing_type} strong={focus === v.view_id} />)}
            {measure && <Measure points={measure} />}
            {form.views!.map((v) => v.align_from && <Measure key={v.view_id} points={[v.align_from as Point]} />)}
          </PlanCanvas>
        ) : <Loading>Loading the linework</Loading>}
        <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm text-soft">
          {[...new Set(a.layers.map((l) => role(l.name)))].filter((r) => r !== "UNKNOWN").map((r) => (
            <li key={r} className="flex items-center gap-1.5"><span className="h-0.5 w-4" style={{ background: ROLE_COLOR[r] }} />{word(r)}</li>
          ))}
        </ul>
      </div>
      <fieldset disabled={!edit} className="space-y-4">
        {(d.open_points.length > 0 || remarks.length > 0) && <Panel title="To check"><Issues items={[...d.open_points, ...remarks]} /></Panel>}
        {guessed.length > 0 && !Object.values(form.layer_roles ?? {}).includes("WALL") && (
          <Panel title="Walls">
            <p className="mb-3">The layer names do not say where the walls are. Judging by the lines, they are on {guessed.map((l, i) => <span key={l.name}>{i > 0 && " and "}<strong>{l.name}</strong></span>)}, shown in black in the drawing.</p>
            <Button small tone="main" onClick={acceptWalls}>Yes, these are the walls</Button>
            <p className="mt-3 text-sm text-soft">If not, choose the wall layer in the list of layers below.</p>
          </Panel>
        )}
        <Panel title="Scale" side={<Badge state={d.scale_status} />}>
          <div className="space-y-3">
            {perUnit ? <p>The first view measures <strong className="num">{a.views[0] ? `${((a.views[0].bounds[2] - a.views[0].bounds[0]) * perUnit).toFixed(2)} × ${((a.views[0].bounds[3] - a.views[0].bounds[1]) * perUnit).toFixed(2)} m` : "–"}</strong> with this scale. Does that look right?</p> : <p className="text-warn">The scale is not known. Choose the drawing unit, or measure something you know the length of.</p>}
            <Select label="One drawing unit is" value={form.calibration ? "measured" : (form.metres_per_unit?.toString() ?? "")}
              onChange={(e) => e.target.value !== "measured" && setForm({ ...form, calibration: null, metres_per_unit: e.target.value ? Number(e.target.value) : null })}
              options={[
                { value: "", label: "Not known" }, ...UNITS.map(([n, v]) => ({ value: String(v), label: n })),
                ...(form.metres_per_unit && !UNITS.some(([, v]) => v === form.metres_per_unit) ? [{ value: String(form.metres_per_unit), label: `${form.metres_per_unit.toPrecision(5)} m (from the drawing)` }] : []),
                ...(form.calibration ? [{ value: "measured", label: `Measured: ${form.calibration.distance_m} m` }] : []),
              ]} />
            {suggestions.length > 0 && (
              <ul className="space-y-1 text-sm">
                {suggestions.map((s, i) => (
                  <li key={i} className="flex items-center justify-between gap-2"><span>{s.detail}</span>
                    {form.metres_per_unit !== s.metres_per_unit && <Button small tone="quiet" onClick={() => setForm({ ...form, calibration: null, metres_per_unit: s.metres_per_unit })}>Use</Button>}
                  </li>
                ))}
              </ul>
            )}
            {!measure ? <Button small onClick={() => setMeasure([])}>Measure two points</Button> : (
              <div className="space-y-2 rounded border border-blue/30 bg-blue-wash p-3">
                <p>{measure.length < 2 ? `Click ${measure.length ? "the second" : "the first"} point in the drawing.` : "How long is this in reality?"}</p>
                <div className="flex items-end gap-2">
                  {measure.length === 2 && <Field label="Real length" type="number" min="0.01" step="0.001" unit="m" value={length} onChange={(e) => setLength(e.target.value)} className="flex-1" />}
                  {measure.length === 2 && <Button tone="main" disabled={!(Number(length) > 0)} onClick={() => { setForm({ ...form, metres_per_unit: null, calibration: { p0: measure[0], p1: measure[1], distance_m: Number(length) } }); setMeasure(null); }}>Use</Button>}
                  <Button onClick={() => setMeasure(null)}>Cancel</Button>
                </div>
              </div>
            )}
          </div>
        </Panel>
        <Panel title={plural(a.views.length, "view")}>
          <ul className="space-y-3">
            {form.views!.map((v, i) => (
              <li key={v.view_id} className="grid grid-cols-2 gap-2 border-b border-line pb-3 last:border-0 last:pb-0">
                <button type="button" className="col-span-2 text-left font-medium hover:text-blue" onClick={() => setFocus(focus === v.view_id ? null : v.view_id)}>
                  {a.views.find((x) => x.view_id === v.view_id)?.title ?? `View ${i + 1}`}
                </button>
                <Select hideLabel label="Shows" value={v.drawing_type} onChange={(e) => changeView(v.view_id, { drawing_type: e.target.value as DrawingType, floor_index: e.target.value === "FLOOR_PLAN" ? (v.floor_index ?? null) : null })} options={TYPES.map((t) => ({ value: t, label: word(t) }))} />
                {v.drawing_type === "FLOOR_PLAN" && (
                  <Select hideLabel label="Floor" value={v.floor_index ?? ""} onChange={(e) => changeView(v.view_id, { floor_index: e.target.value === "" ? null : Number(e.target.value) })}
                    options={[{ value: "", label: "Which floor?" }, ...[-2, -1, 0, 1, 2, 3, 4, 5, 6, 7, 8].map((n) => ({ value: String(n), label: floorName(n) }))]} />
                )}
                {v.drawing_type === "FLOOR_PLAN" && plans > 1 && (
                  <Button small tone="quiet" className="col-span-2 justify-self-start" onClick={() => { setMeasure(null); setAligning(v.view_id); setFocus(v.view_id); }}>
                    {aligning === v.view_id ? "Click the point in the drawing" : v.align_from ? "Reference point set. Change it" : "Set a reference point"}
                  </Button>
                )}
              </li>
            ))}
          </ul>
          {plans > 1 && <p className="mt-3 text-sm text-soft">Floors are placed over each other by their outlines. If they differ, set the same reference point, such as a stair corner, on every plan.</p>}
        </Panel>
        <Panel title={plural(a.layers.length, "layer")}>
          <ul className="max-h-[420px] space-y-1.5 overflow-y-auto pr-1">
            {[...a.layers].sort((x, y) => y.line_count! - x.line_count!).map((l) => (
              <li key={l.name} className="grid grid-cols-[1fr_140px] items-center gap-2" title={l.reason}>
                <span className="min-w-0"><span className="block truncate font-medium">{l.name}</span><span className="text-sm text-soft">{plural(l.line_count! + l.arc_count!, "line")}{l.text_count ? `, ${plural(l.text_count, "text")}` : ""}{!form.layer_roles?.[l.name] && l.confidence! < 0.6 && l.suggested_role !== "UNKNOWN" ? ", not sure" : ""}</span></span>
                <Select hideLabel label={`Layer ${l.name} contains`} value={role(l.name)} onChange={(e) => setForm({ ...form, layer_roles: { ...form.layer_roles, [l.name]: e.target.value as LayerRole } })} options={ROLES.map((r) => ({ value: r, label: word(r) }))} />
              </li>
            ))}
          </ul>
        </Panel>
        {edit && (
          <div className="sticky bottom-0 -mx-1 space-y-2 border-t border-line bg-desk px-1 py-3">
            <Problem error={save.error} />
            {d.status !== "CONFIRMED" || dirty ? <Button tone="main" className="w-full" busy={save.isPending} onClick={() => save.mutate(form)}>Confirm this drawing</Button>
              : next || <p className="text-soft">Confirmed. Other drawings still need a review.</p>}
          </div>
        )}
      </fieldset>
    </div>
  );
}

function extent(p?: Preview): Box {
  if (!p?.lines.length) return [0, 0, 1, 1];
  let [a, b, c, d] = [Infinity, Infinity, -Infinity, -Infinity];
  for (const [, x0, y0, x1, y1] of p.lines) { a = Math.min(a, x0, x1); b = Math.min(b, y0, y1); c = Math.max(c, x0, x1); d = Math.max(d, y0, y1); }
  return [a, b, c, d];
}

/** Nearest line end, if one is close to the click. */
function snap(p: Point, preview: Preview): Point {
  let best: Point = p;
  let gap = (extent(preview)[2] - extent(preview)[0]) * 0.008;
  for (const [, x0, y0, x1, y1] of preview.lines) for (const q of [[x0, y0], [x1, y1]] as Point[]) {
    const d = distance(p, q);
    if (d < gap) [best, gap] = [q, d];
  }
  return best;
}

/** One path per layer keeps large drawings responsive. */
export function Linework({ p, role, faint }: { p: Preview; role?: (layer: string) => string; faint?: boolean }) {
  const paths = useMemo(() => {
    const out = p.layers.map(() => [] as string[]);
    for (const [l, x0, y0, x1, y1] of p.lines) out[l].push(`M${x0} ${y0}L${x1} ${y1}`);
    for (const [l, cx, cy, r, s, e] of p.arcs) {
      const sweep = (((e - s) % 360) + 360) % 360 || 360;
      const at = (deg: number) => `${cx + r * Math.cos((deg * Math.PI) / 180)} ${cy + r * Math.sin((deg * Math.PI) / 180)}`;
      out[l].push(sweep === 360 ? `M${at(0)}A${r} ${r} 0 0 1 ${at(180)}A${r} ${r} 0 0 1 ${at(360)}` : `M${at(s)}A${r} ${r} 0 ${sweep > 180 ? 1 : 0} 1 ${at(s + sweep)}`);
    }
    return out.map((x) => x.join(""));
  }, [p]);
  const px = usePx();
  return (
    <g fill="none" className="pointer-events-none">
      {paths.map((d, i) => {
        const r = role?.(p.layers[i]) ?? "UNKNOWN";
        return d && r !== "IGNORE" ? <path key={i} d={d} stroke={faint ? "#d98a00" : ROLE_COLOR[r]} strokeWidth={r === "WALL" ? 1.7 : 1} strokeOpacity={faint ? 0.5 : 1} vectorEffect="non-scaling-stroke" /> : null;
      })}
      {!faint && p.texts.map(([l, x, y, h, rot, t], i) => Number(h) / px > 5 && (
        <text key={i} transform={`translate(${x} ${y}) rotate(${rot}) scale(1 -1)`} fontSize={Number(h)} fill={ROLE_COLOR[role?.(p.layers[Number(l)]) ?? "TEXT"]} stroke="none">{t}</text>
      ))}
    </g>
  );
}

function Frame({ v, chosen, strong }: { v: DrawingView; chosen?: DrawingType; strong: boolean }) {
  const [x0, y0, x1, y1] = v.bounds;
  const px = usePx();
  const g = 10 * px;
  return (
    <g className="pointer-events-none">
      <path d={path([[x0 - g, y0 - g], [x1 + g, y0 - g], [x1 + g, y1 + g], [x0 - g, y1 + g]], true)} fill="none" stroke="#1b74ad" strokeWidth={strong ? 2.5 : 1.2} strokeDasharray="7 5" vectorEffect="non-scaling-stroke" />
      <Mark at={[(x0 + x1) / 2, y1]} dy={-22} color="#12507a" bold>{v.title ?? word(chosen)}</Mark>
    </g>
  );
}

function Measure({ points }: { points: Point[] }) {
  const px = usePx();
  return (
    <g>
      {points.length === 2 && <path d={path(points)} stroke="#c2352a" strokeWidth={2} vectorEffect="non-scaling-stroke" />}
      {points.map((p, i) => <circle key={i} cx={p[0]} cy={p[1]} r={5 * px} fill="#c2352a" stroke="#fff" strokeWidth={1.5} vectorEffect="non-scaling-stroke" />)}
    </g>
  );
}
