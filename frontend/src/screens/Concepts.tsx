import { Sparkles } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { api } from "../api/client";
import { isBusy, useBuilding, useBuildings, useCanEdit, useConcept, useJobOf, useProject, useSend, useSystem } from "../api/hooks";
import type { Building, Concept, ConceptDetail, Job, Uabm } from "../api/types";
import { Decide, Swatches, useCurrentConcept } from "../components/Design";
import { Elevation } from "../components/Elevation";
import { Before, JobState } from "../components/Shell";
import { Badge, Button, cx, Dialog, Empty, Facts, Loading, Panel, Problem, Screen, Select, Tick } from "../components/ui";
import { SIDES, type Side } from "../lib/elevation";
import { metres, plural, word } from "../lib/words";

const STYLES = [
  ["CONTEMPORARY", "Clean volumes, framed entrance, strong contrast"], ["MINIMALIST", "Plain planes, thin edges, very few materials"],
  ["TROPICAL", "Deep shade, timber screens, sloping roof where it fits"], ["TRADITIONAL", "Pitched roof, warm materials, base course"],
] as const;

export function Concepts() {
  const buildings = useBuildings();
  const building = buildings.data?.find((b) => b.status === "APPROVED");
  const { list, id, pick, detail } = useCurrentConcept();
  const [asking, setAsking] = useState(false);
  const edit = useCanEdit();
  const job = useJobOf("concept");
  if (buildings.isPending || list.isPending) return <Screen title="Exterior concepts"><Loading /></Screen>;
  if (!building) return <Screen title="Exterior concepts"><Before title="Approve the building first" to="geometry" action="Go to geometry">Designs are based on an approved building, so nothing shifts underneath them.</Before></Screen>;
  const current = list.data?.filter((c) => c.building_current) ?? [];
  const older = list.data?.filter((c) => !c.building_current) ?? [];
  return (
    <Screen title="Exterior concepts" lead="Every design keeps your walls, doors and windows. Compare them, then approve one."
      actions={edit && <Button tone={current.length ? "plain" : "main"} disabled={isBusy(job)} onClick={() => setAsking(true)}><Sparkles size={16} />{current.length ? "Generate more" : "Generate designs"}</Button>}>
      <div className="space-y-5">
        <JobState job={job} />
        <Problem error={list.error} />
        {!current.length && !isBusy(job) && <Empty title="No designs yet" action={edit && <Button tone="main" onClick={() => setAsking(true)}>Generate designs</Button>}>Choose one or more styles. You can change colours, roof and details later.</Empty>}
        <ul className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{current.map((c) => <Card key={c.id} c={c} chosen={c.id === id} onPick={() => pick(c.id)} />)}</ul>
        {detail.data?.building_current && <Detail key={detail.data.id} c={detail.data} />}
        {older.length > 0 && <details className="rounded-md border border-line bg-sheet p-4"><summary className="font-medium">{plural(older.length, "design")} for earlier building versions</summary><ul className="mt-3 grid gap-4 md:grid-cols-2 2xl:grid-cols-4">{older.map((c) => <Card key={c.id} c={c} chosen={false} onPick={() => pick(c.id)} />)}</ul></details>}
      </div>
      <Dialog title="Generate designs" open={asking} onClose={() => setAsking(false)}><Ask building={building} done={() => setAsking(false)} /></Dialog>
    </Screen>
  );
}

function Card({ c, chosen, onPick }: { c: Concept; chosen: boolean; onPick: () => void }) {
  const { data } = useConcept(c.id);
  const building = useBuilding(c.building_version_id);
  return (
    <li>
      <button type="button" onClick={onPick} aria-pressed={chosen} className={cx("flex h-full w-full flex-col overflow-hidden rounded-md border-2 bg-sheet text-left", chosen ? "border-blue" : "border-line hover:border-soft")}>
        <span className="sheet-grid block w-full border-b border-line p-3">{data && building.data ? <Elevation building={building.data.uabm} design={data.concept} className="h-40 w-full" /> : <span className="block h-40" />}</span>
        <span className="flex w-full flex-1 flex-col gap-2 p-3.5">
          <span className="flex items-start justify-between gap-2"><span className="font-semibold">{c.name}</span><span className="num text-sm text-soft">v{c.version}</span></span>
          <span className="line-clamp-2 flex-1 text-sm text-soft">{c.design_intent}</span>
          <span className="flex flex-wrap items-center justify-between gap-2"><Swatches colors={c.colors} /><Badge state={c.status === "PROPOSED" ? c.outcome : c.status}>{c.status === "PROPOSED" ? (c.outcome === "APPROVED" ? "Fits the building" : word(c.outcome)) : undefined}</Badge></span>
        </span>
      </button>
    </li>
  );
}

function Detail({ c }: { c: ConceptDetail }) {
  const { data: building } = useBuilding(c.building_version_id);
  const [side, setSide] = useState<Side>("FRONT");
  const d = c.concept;
  const count = new Map<string, number>();
  const around = d.elements.filter((e) => e.group === "SETTING");
  for (const k of [...d.components, ...d.elements.filter((e) => e.group !== "SETTING")]) count.set(k.component_type, (count.get(k.component_type) ?? 0) + 1);
  const roof = d.roofs[0];
  return (
    <div className="grid items-start gap-4 xl:grid-cols-[1fr_440px]">
      <Panel title={`${d.name}, version ${c.version}`} side={<SideTabs side={side} onChange={setSide} />}>
        {building && <Elevation building={building.uabm} design={d} side={side} className="max-h-[420px] w-full" />}
        <p className="mt-3 text-sm text-soft">Schematic elevation for comparing designs. The 3D model shows exact shapes.</p>
        <h3 className="mt-5 font-semibold">Why it looks like this</h3>
        <p className="mt-1">{d.design_intent}</p>
        <ul className="mt-2 list-disc space-y-1 pl-5">{d.rationale.map((r, i) => <li key={i}>{r}</li>)}</ul>
      </Panel>
      <div className="space-y-4">
        <Panel title="Decision" side={c.status === "PROPOSED" && <Badge state={c.outcome}>{c.outcome === "APPROVED" ? "Passed the fit check" : word(c.outcome)}</Badge>}>
          <Decide c={c} />
          <Link to={`../adaptability?c=${c.id}`} className="mt-3 inline-block text-blue underline">See the full fit check</Link>
        </Panel>
        <Panel title="Design">
          <Facts items={[
            ["Style", word(c.style)], ["Roof", roof ? `${word(roof.roof_type)}${roof.pitch_degrees ? `, ${roof.pitch_degrees}°` : ""}` : "–"], ["Parapet", roof?.parapet_height ? metres(roof.parapet_height) : "None"],
            ["Added parts", [...count].map(([k, n]) => `${n} × ${word(k).toLowerCase()}`).join(", ") || "None"],
            ["Around the house", around.length ? "Boundary wall, gate, paving and road, for presentation only" : "Nothing"],
            ["Made by", c.generator === "AI" ? `AI (${c.generator_model}), placed by rules` : "Rule-based designer"],
          ]} />
          <ul className="mt-4 space-y-1.5">{d.materials.map((m) => <li key={m.material_id} className="flex items-center gap-2.5"><span className="size-6 rounded border border-line" style={{ background: m.base_color }} aria-hidden /><span className="flex-1">{m.name}</span><span className="num text-sm text-soft">{m.base_color}</span></li>)}</ul>
        </Panel>
      </div>
    </div>
  );
}

export function SideTabs({ side, onChange }: { side: Side; onChange: (s: Side) => void }) {
  return <div className="flex" role="tablist" aria-label="Side">{SIDES.map((s) => <button key={s} type="button" role="tab" aria-selected={side === s} onClick={() => onChange(s)} className={cx("rounded px-2.5 py-1 text-sm", side === s ? "bg-blue-wash font-medium text-blue-dark" : "text-soft hover:bg-desk")}>{word(s)}</button>)}</div>;
}

const ROOFS = [["", "Let the designer choose"], ["FLAT", "Flat with parapet"], ["GABLE", "Gable"], ["HIP", "Hip"]];
/** Pitched roofs are built on straight outlines without courtyards. */
const pitchable = (u?: Uabm) => !!u && !u.building.has_curves && !u.building.has_courtyard;

function Ask({ building, done }: { building: Building; done: () => void }) {
  const { data: system } = useSystem();
  const { data: project } = useProject();
  const { data } = useBuilding(building.id);
  const [styles, setStyles] = useState<string[]>(STYLES.map(([s]) => s));
  const [main, setMain] = useState<string | null>(null);
  const [accent, setAccent] = useState<string | null>(null);
  const send = useSend((preferences: object) => api.post<Job>("/concepts/generate", { building_id: building.id, preferences }), done);
  const ai = system?.ai_available && project?.allow_ai;
  return (
    <form className="space-y-4" onSubmit={(e) => {
      e.preventDefault();
      const f = new FormData(e.currentTarget);
      send.mutate({ styles, roof_type: f.get("roof") || null, primary_color: main, accent_color: accent, parapet_height: f.get("parapet") ? Number(f.get("parapet")) : null, sunshades: f.get("sunshades") === "on", stair_tower: f.get("stair_tower") === "on", setting: f.get("setting") === "on", notes: f.get("notes") });
    }}>
      <fieldset><legend className="mb-1 font-medium">Styles</legend>
        {STYLES.map(([s, note]) => <Tick key={s} label={word(s)} note={note} checked={styles.includes(s)} onChange={(e) => setStyles(e.target.checked ? [...styles, s] : styles.filter((x) => x !== s))} />)}
      </fieldset>
      <div className="grid grid-cols-2 gap-3">
        <Select label="Roof" name="roof" options={ROOFS.map(([value, label]) => ({ value, label }))} disabled={!pitchable(data?.uabm)} hint={data && !pitchable(data.uabm) ? "Flat, because of the courtyard or curve" : undefined} />
        <div><label htmlFor="parapet" className="mb-1 block text-sm font-medium">Parapet height</label><div className="relative"><input id="parapet" name="parapet" type="number" min="0" max="2" step="0.05" placeholder="As entered" className="num min-h-10 w-full rounded border border-line px-2.5 pr-9" /><span className="pointer-events-none absolute inset-y-0 right-3 flex items-center text-sm text-soft">m</span></div></div>
        <Color label="Main wall colour" value={main} onChange={setMain} /><Color label="Accent colour" value={accent} onChange={setAccent} />
      </div>
      <fieldset><legend className="mb-1 font-medium">Add</legend>
        <Tick name="sunshades" defaultChecked label="Sunshades over windows" />
        <Tick name="stair_tower" defaultChecked label="Stair tower" note="Where the plan shows a stair in front of the house. In the two modern styles with a flat roof." />
        <Tick name="setting" defaultChecked label="Boundary wall, gate and road" note="They show the house in its street and are no part of the building." />
      </fieldset>
      <div><label htmlFor="notes" className="mb-1 block text-sm font-medium">Notes{!ai && <span className="font-normal text-soft">, kept with the design but only read by the AI designer</span>}</label><textarea id="notes" name="notes" rows={2} maxLength={2000} className="w-full rounded border border-line px-2.5 py-2" /></div>
      <Problem error={send.error} />
      <div className="flex items-center justify-between gap-3"><span className="text-sm text-soft">{ai ? `Designed with ${system?.ai_design_model}` : "Designed by rules, without an AI service"}</span><Button type="submit" tone="main" busy={send.isPending} disabled={!styles.length}>{`Generate ${plural(styles.length, "design")}`}</Button></div>
    </form>
  );
}

function Color({ label, value, onChange }: { label: string; value: string | null; onChange: (v: string | null) => void }) {
  return (
    <div>
      <span className="mb-1 block text-sm font-medium">{label}</span>
      <div className="flex items-center gap-2">
        <input type="color" aria-label={label} value={value ?? "#eceae4"} onChange={(e) => onChange(e.target.value)} className="h-10 w-14 rounded border border-line bg-sheet p-1" />
        {value ? <Button small tone="quiet" onClick={() => onChange(null)}>Reset</Button> : <span className="text-sm text-soft">From the style</span>}
      </div>
    </div>
  );
}
