import { useEffect, useState } from "react";
import { api } from "../api/client";
import { useCanEdit, useItem, useSend } from "../api/hooks";
import type { BuildingDetail, Heights as HeightsIn, Uabm } from "../api/types";
import { BuildingScreen } from "../components/Building";
import { Button, Field, Note, Panel, Problem, Select, Tick } from "../components/ui";
import { metres, word } from "../lib/words";

export const Heights = () => (
  <BuildingScreen title="Heights and site" lead="A floor plan does not show heights. Enter them here; nothing is assumed behind your back.">{(b) => <Form key={b.id} b={b} />}</BuildingScreen>
);

type Name = Exclude<keyof HeightsIn, "levels" | "openings" | "replace">;
const GROUPS: { title: string; fields: [Name, string, string?][] }[] = [
  { title: "Building", fields: [["plinth_height", "Plinth above ground"], ["slab_thickness", "Floor slab thickness"], ["parapet_height", "Parapet above the roof"]] },
  { title: "Openings, measured from the floor", fields: [["window_sill", "Window sill"], ["window_head", "Window head"], ["door_head", "Door head"], ["ventilator_sill", "Ventilator sill"], ["ventilator_head", "Ventilator head"]] },
];
const TYPES = ["House", "Villa", "Apartment building", "Mixed use", "Commercial", "Other"];

function Form({ b }: { b: BuildingDetail }) {
  const u = b.uabm;
  const edit = useCanEdit() && b.status !== "SUPERSEDED";
  const hint = useItem<HeightsIn>(`/buildings/${b.id}/height-suggestions`);
  const [values, setValues] = useState<Record<string, string>>({});
  const [replace, setReplace] = useState(false);
  const missing = b.blockers.some((i) => i.code === "HEIGHT_UNKNOWN");
  useEffect(() => {
    if (!hint.data) return;
    const v: Record<string, string> = {};
    for (const [k, x] of Object.entries(hint.data)) if (typeof x === "number") v[k] = String(x);
    for (const l of hint.data.levels) if (l.floor_to_floor != null) v[`level:${l.floor_id}`] = String(l.floor_to_floor);
    setValues(v);
  }, [hint.data]);
  const save = useSend((body: object) => api.put<BuildingDetail>(`/buildings/${b.id}/heights`, body));
  const site = useSend((body: object) => api.put<BuildingDetail>(`/buildings/${b.id}/site`, body));
  const set = (k: string) => (e: React.ChangeEvent<HTMLInputElement>) => setValues({ ...values, [k]: e.target.value });
  const num = (k: string) => (values[k] ? Number(values[k]) : null);
  const floors = [...u.floors].sort((x, y) => y.level_index - x.level_index);
  const listed = u.floors.flatMap((f) => f.openings).filter((o) => o.scheduled_height).length;
  const kinds = new Set(u.floors.flatMap((f) => f.openings.map((o) => o.opening_type)));
  return (
    <div className="grid items-start gap-4 xl:grid-cols-[1fr_420px]">
      <div className="space-y-4">
        {missing && <Note tone="warn" title="These are common values, not values from your drawing">Check them against your sections or your own standard, then confirm.</Note>}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const body: Record<string, unknown> = { replace, levels: floors.map((f) => ({ floor_id: f.floor_id, floor_to_floor: num(`level:${f.floor_id}`) })), openings: [] };
            for (const g of GROUPS) for (const [k] of g.fields) body[k] = num(k);
            save.mutate(body);
          }}
        >
          <fieldset disabled={!edit}>
            <Panel title="Heights">
              <h3 className="mb-2 font-medium">Storey height, floor to floor</h3>
              <div className="grid gap-3 sm:grid-cols-3">
                {floors.map((f) => <Field key={f.floor_id} label={f.name} type="number" min="2" max="12" step="0.01" unit="m" required value={values[`level:${f.floor_id}`] ?? ""} onChange={set(`level:${f.floor_id}`)} />)}
              </div>
              {GROUPS.map((g) => (
                <div key={g.title} className="mt-5">
                  <h3 className="mb-2 font-medium">{g.title}</h3>
                  <div className="grid gap-3 sm:grid-cols-3">
                    {g.fields.filter(([k]) => !k.startsWith("ventilator") || kinds.has("VENTILATOR")).map(([k, name]) => <Field key={k} label={name} type="number" min="0" step="0.01" unit="m" value={values[k] ?? ""} onChange={set(k)} />)}
                  </div>
                </div>
              ))}
              {listed > 0 && !replace && <p className="mt-4 text-sm text-soft">{listed === 1 ? "One window has its height" : `${listed} windows have their height`} in the schedule on your drawing. For these, the sill is the head height you enter less that height.</p>}
              <div className="mt-4"><Tick label="Also replace heights that were read from a door and window schedule" checked={replace} onChange={(e) => setReplace(e.target.checked)} /></div>
              <Problem error={save.error} className="mt-3" />
              {edit && <Button type="submit" tone="main" className="mt-4" disabled={hint.isPending} busy={save.isPending}>{missing ? "Confirm these heights" : "Save heights"}</Button>}
            </Panel>
          </fieldset>
        </form>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            const n = (k: string) => (f.get(k) ? Number(f.get(k)) : null);
            site.mutate({ ...u.site, latitude: n("latitude"), longitude: n("longitude"), constraints: String(f.get("constraints")).split("\n").map((s) => s.trim()).filter(Boolean), building_type: f.get("type") || null });
          }}
        >
          <fieldset disabled={!edit}>
            <Panel title="Site and use">
              <div className="grid gap-3 sm:grid-cols-3">
                <Select label="Building type" name="type" defaultValue={u.building.building_type ?? ""} options={[{ value: "", label: "Not set" }, ...[...new Set([...TYPES, ...(u.building.building_type ? [u.building.building_type] : [])])].map((t) => ({ value: t, label: t === t.toUpperCase() ? word(t) : t }))]} />
                <Field label="Latitude" name="latitude" type="number" step="any" min="-90" max="90" unit="°" defaultValue={u.site.latitude ?? ""} hint="Gives renders the real sun when north is known" />
                <Field label="Longitude" name="longitude" type="number" step="any" min="-180" max="180" unit="°" defaultValue={u.site.longitude ?? ""} />
              </div>
              <label htmlFor="constraints" className="mt-4 mb-1 block text-sm font-medium">Site constraints, one per line</label>
              <textarea id="constraints" name="constraints" rows={3} defaultValue={u.site.constraints.join("\n")} className="w-full rounded border border-line px-2.5 py-2" />
              <p className="text-sm text-soft">Kept with the project and printed in the report. They are not checked automatically.</p>
              <Problem error={site.error} className="mt-3" />
              {edit && <Button type="submit" className="mt-3" busy={site.isPending}>Save site</Button>}
            </Panel>
          </fieldset>
        </form>
      </div>
      <Panel title="Section"><Section u={u} values={values} /></Panel>
    </div>
  );
}

/** Live diagram of the values in the form. */
function Section({ u, values }: { u: Uabm; values: Record<string, string> }) {
  const n = (k: string, or = 0) => (values[k] ? Number(values[k]) || or : or);
  const floors = [...u.floors].sort((a, b) => a.level_index - b.level_index);
  let z = n("plinth_height");
  const start = z;
  const rows = floors.map((f) => { const from = z; z += n(`level:${f.floor_id}`, 3); return { f, from, to: z }; });
  const top = z + n("parapet_height");
  const s = 300 / Math.max(top, 4);
  const y = (v: number) => 330 - v * s;
  const slab = Math.max(3, n("slab_thickness", 0.15) * s);
  return (
    <svg viewBox="0 0 380 360" className="w-full" role="img" aria-label="Section through the building with the entered heights">
      <line x1="0" x2="380" y1={y(0)} y2={y(0)} stroke="#15222e" strokeWidth="2" />
      <rect x="70" y={y(start)} width="190" height={start * s} fill="#cdd5da" />
      {rows.map(({ f, from, to }) => (
        <g key={f.floor_id}>
          <rect x="70" y={y(to)} width="8" height={(to - from) * s} fill="#15222e" /><rect x="252" y={y(to)} width="8" height={(to - from) * s} fill="#15222e" />
          <rect x="70" y={y(to)} width="190" height={slab} fill="#55646f" />
          {values.window_head && <rect x="69" y={y(from + n("window_head"))} width="10" height={Math.max(0, (n("window_head") - n("window_sill")) * s)} fill="#a9c3d1" stroke="#1b74ad" />}
          {values.door_head && f.level_index === 0 && <rect x="251" y={y(from + n("door_head"))} width="10" height={n("door_head") * s} fill="#e8c9ab" stroke="#b5611a" />}
          <text x="165" y={y((from + to) / 2)} textAnchor="middle" fontSize="13" fill="#15222e">{f.name}</text>
          <line x1="285" x2="285" y1={y(from)} y2={y(to)} stroke="#55646f" /><line x1="280" x2="290" y1={y(to)} y2={y(to)} stroke="#55646f" /><line x1="280" x2="290" y1={y(from)} y2={y(from)} stroke="#55646f" />
          <text x="294" y={y((from + to) / 2) + 4} fontSize="12" className="num" fill="#15222e">{metres(to - from)}</text>
          <text x="62" y={y(from) + 4} textAnchor="end" fontSize="11" className="num" fill="#55646f">+{from.toFixed(2)}</text>
        </g>
      ))}
      <rect x="70" y={y(top)} width="8" height={(top - z) * s} fill="#8a979f" /><rect x="252" y={y(top)} width="8" height={(top - z) * s} fill="#8a979f" />
      <text x="62" y={y(top) + 4} textAnchor="end" fontSize="11" className="num" fill="#55646f">+{top.toFixed(2)}</text>
    </svg>
  );
}
