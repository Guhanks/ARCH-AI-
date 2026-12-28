import { useMemo, useState } from "react";
import { useNavigate } from "react-router";
import { api } from "../api/client";
import { useBuilding, useCanEdit, useConcept, useModel, useSend } from "../api/hooks";
import type { Change, Material, Revision } from "../api/types";
import { ModelPicker, useCurrentModel } from "../components/Design";
import { ModelViewer } from "../components/ModelViewer";
import { Before } from "../components/Shell";
import { Button, cx, Loading, Note, Panel, Problem, Screen, Select } from "../components/ui";
import { plural, word } from "../lib/words";

type Texture = Material["texture"];
const TEXTURES: Texture[] = ["NONE", "PLASTER", "BRICK", "STONE", "WOOD", "CONCRETE", "TILE", "METAL", "TRAVERTINE", "SLATE", "VENEER", "PAVERS", "GRASS", "ASPHALT"];
type Look = { color: string; texture: Texture };

export function Materials() {
  const model = useCurrentModel();
  const { data: m, error } = useModel(model.id);
  const { data: concept } = useConcept(m?.concept_id);
  const { data: building } = useBuilding(concept?.building_version_id);
  const go = useNavigate();
  const edit = useCanEdit() && concept?.status === "APPROVED" && concept.building_current;
  const [looks, setLooks] = useState<Record<string, Look>>({});
  const [sides, setSides] = useState<Record<string, string>>({});
  const [selected, setSelected] = useState<string | null>(null);
  const send = useSend((changes: Change[]) => api.post<Revision>("/revisions", { concept_id: m!.concept_id, changes }), () => go("../changes"));
  const used = useMemo(() => new Map((m?.manifest.materials ?? []).map((x) => [x.material_id, m!.manifest.components.filter((c) => c.material_id === x.material_id).length])), [m]);
  const colors = useMemo(() => Object.fromEntries(Object.entries(looks).map(([id, l]) => [id, l.color])), [looks]);
  if (model.list.data?.length === 0) return <Screen title="Materials"><Before title="Build the 3D model first" to="model" action="Go to the 3D model">Colours and finishes are edited on the finished model.</Before></Screen>;
  if (!m || !concept || !building) return <Screen title="Materials"><Problem error={error} />{!error && <Loading />}</Screen>;

  const original = (x: Material): Look => ({ color: x.base_color, texture: x.texture });
  const set = (x: Material, change: Partial<Look>) => {
    const next = { ...(looks[x.material_id] ?? original(x)), ...change };
    const { [x.material_id]: _, ...rest } = looks;
    setLooks(next.color.toLowerCase() === x.base_color.toLowerCase() && next.texture === x.texture ? rest : { ...rest, [x.material_id]: next });
  };
  // A facade can hold more than one material (one per floor), so the side starts at "as designed".
  const present = [...new Set(building.uabm.facades.map((f) => f.side).filter(Boolean))] as string[];
  const changes: Change[] = [
    ...Object.entries(looks).map(([material_id, l]) => ({ operation: "SET_MATERIAL_COLOR", material_id, color: l.color, texture: l.texture }) as Change),
    ...Object.entries(sides).filter(([, id]) => id).map(([facade_side, material_id]) => ({ operation: "SET_FACADE_MATERIAL", facade_side, material_id }) as Change),
  ];
  const picked = m.manifest.components.find((c) => c.component_id === selected)?.material_id;
  return (
    <Screen title="Materials" lead="Colours show in the model straight away. Finishes and assignments are applied when you send the change." actions={<>
      <ModelPicker model={model} />
      {changes.length > 0 && <Button onClick={() => { setLooks({}); setSides({}); }}>Undo all</Button>}
      {edit && <Button tone="main" disabled={!changes.length} busy={send.isPending} onClick={() => send.mutate(changes)}>{changes.length ? `Send ${plural(changes.length, "change")}` : "Send changes"}</Button>}
    </>}>
      <Problem error={send.error} className="mb-4" />
      {!edit && <Note className="mb-4">{concept.building_current ? "You can look at the materials here. Editing needs the editor role and an approved design." : "This model belongs to an earlier building version, so it can no longer be changed."}</Note>}
      <div className="grid items-start gap-4 xl:grid-cols-[1fr_420px]">
        <div className="xl:sticky xl:top-4">
          <ModelViewer modelId={m.id} components={m.manifest.components} colors={colors} selected={selected} onSelect={setSelected} front={m.manifest.front_direction} className="h-[60vh] min-h-[420px] xl:h-[calc(100vh-190px)]" />
          <p className="mt-2 text-sm text-soft">Click a part to find its material in the list.</p>
        </div>
        <fieldset disabled={!edit} className="space-y-4">
          <Panel title="Materials">
            <ul className="divide-y divide-line">
              {m.manifest.materials.filter((x) => used.get(x.material_id)).map((x) => {
                const now = looks[x.material_id] ?? original(x);
                return (
                  <li key={x.material_id} className={cx("grid grid-cols-[44px_1fr_130px] items-center gap-3 rounded px-1 py-2.5", picked === x.material_id && "bg-blue-wash")}>
                    <input type="color" aria-label={`Colour of ${x.name}`} value={now.color.toLowerCase()} onChange={(e) => set(x, { color: e.target.value.toUpperCase() })} className="h-10 w-11 rounded border border-line bg-sheet p-0.5" />
                    <span className="min-w-0"><span className="block truncate font-medium">{x.name}</span><span className="text-sm text-soft">{plural(used.get(x.material_id)!, "part")}{looks[x.material_id] && <button type="button" className="ml-2 text-blue underline" onClick={() => set(x, original(x))}>Undo</button>}</span></span>
                    <Select hideLabel label={`Finish of ${x.name}`} value={now.texture} onChange={(e) => set(x, { texture: e.target.value as Texture })} options={TEXTURES.map((t) => ({ value: t, label: t === "NONE" ? "Smooth" : word(t) }))} />
                  </li>
                );
              })}
            </ul>
          </Panel>
          <Panel title="Walls by side">
            <div className="space-y-2">
              {present.map((s) => (
                <div key={s} className="grid grid-cols-[110px_1fr] items-center gap-3"><span>{word(s)}</span>
                  <Select hideLabel label={`Wall material, ${word(s)}`} value={sides[s] ?? ""} onChange={(e) => setSides({ ...sides, [s]: e.target.value })} options={[{ value: "", label: "As designed" }, ...concept.concept.materials.filter((x) => !x.transmission).map((x) => ({ value: x.material_id, label: x.name }))]} />
                </div>
              ))}
            </div>
          </Panel>
        </fieldset>
      </div>
    </Screen>
  );
}
