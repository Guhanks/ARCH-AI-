import { useMemo, useState } from "react";
import { Link } from "react-router";
import { api } from "../api/client";
import { isBusy, useBuildings, useCanEdit, useConcept, useConcepts, useJobOf, useModel, useSend } from "../api/hooks";
import type { Component, Job, ModelDetail } from "../api/types";
import { ModelPicker, useCurrentModel } from "../components/Design";
import { ModelViewer } from "../components/ModelViewer";
import { Before, JobState } from "../components/Shell";
import { Badge, Button, cx, Empty, Facts, Loading, Note, Panel, Problem, Screen, Tick } from "../components/ui";
import { floorName, word } from "../lib/words";
import { Checks, Findings, Verdict } from "./Adaptability";

export function ModelScreen() {
  const concepts = useConcepts();
  const buildings = useBuildings();
  const model = useCurrentModel();
  const detail = useModel(model.id);
  const edit = useCanEdit();
  const job = useJobOf("model");
  const build = useSend((id: string) => api.post<Job>("/models/generate", { concept_id: id }));
  const chosen = concepts.data?.find((c) => c.status === "APPROVED" && c.building_current);
  const built = model.list.data?.some((m) => m.concept_id === chosen?.id && m.status === "VALIDATED");
  if (concepts.isPending || model.list.isPending || buildings.isPending) return <Screen title="3D model"><Loading /></Screen>;
  if (!chosen && !model.list.data?.length) return <Screen title="3D model"><Before title="Approve a design first" to="concepts" action="Go to concepts">The model is built from the design you approve.</Before></Screen>;
  const button = edit && chosen && <Button tone={built ? "plain" : "main"} busy={build.isPending || isBusy(job)} onClick={() => build.mutate(chosen.id)}>{built ? "Build again" : `Build "${chosen.name}" in 3D`}</Button>;
  return (
    <Screen title="3D model" lead="Built from the approved design, then measured against your drawing before it is released." actions={<><ModelPicker model={model} />{!built && button}</>}>
      <div className="space-y-4">
        <JobState job={job} />
        <Problem error={build.error ?? detail.error} />
        {!model.id && !isBusy(job) && <Empty title="Ready to build" action={button}>Every wall, window and facade part becomes its own object that you can select later.</Empty>}
        {detail.data && <Inspect key={detail.data.id} m={detail.data} />}
      </div>
    </Screen>
  );
}

function Inspect({ m }: { m: ModelDetail }) {
  const parts = m.manifest.components;
  const [selected, setSelected] = useState<string | null>(null);
  const [off, setOff] = useState<Set<string>>(new Set());
  const { data: concept } = useConcept(m.concept_id);
  const types = useMemo(() => [...new Set(parts.map((c) => c.component_type))], [parts]);
  const floors = useMemo(() => [...new Set(parts.map((c) => c.floor_id).filter(Boolean))] as string[], [parts]);
  const hidden = useMemo(() => new Set(parts.filter((c) => off.has(`t:${c.component_type}`) || (c.floor_id && off.has(`f:${c.floor_id}`)) || off.has(`o:${c.origin_type}`) || (!c.floor_id && off.has("around"))).map((c) => c.component_id)), [parts, off]);
  const flip = (k: string) => { const n = new Set(off); if (!n.delete(k)) n.add(k); setOff(n); };
  const part = parts.find((c) => c.component_id === selected);
  const v = m.validation;
  return (
    <div className="grid items-start gap-4 xl:grid-cols-[1fr_390px]">
      <div className="space-y-4">
        <ModelViewer modelId={m.id} components={parts} hidden={hidden} selected={selected} onSelect={setSelected} front={m.manifest.front_direction} className="h-[62vh] min-h-[420px]" />
        <p className="text-sm text-soft">Drag to turn, scroll to zoom, right-drag to move. Click a part to inspect it.</p>
        {v && <>
          <Verdict r={v.gate} model />
          <Checks r={v.gate} />
          {v.integrity.length > 0 && <Panel title="File problems"><Findings items={v.integrity} /></Panel>}
        </>}
      </div>
      <div className="space-y-4">
        <Panel title={`Model ${m.version}`} side={<Badge state={m.status} />}>
          <Facts items={[["Design", m.concept_name], ["Parts", m.components], ["Size", <span className="num" key="s">{m.manifest.bounds_max.map((x, i) => (x - m.manifest.bounds_min[i]).toFixed(2)).join(" × ")} m</span>]]} />
          {m.status === "VALIDATED" && <div className="mt-4 flex flex-wrap gap-2">{[["../renders", "Render"], ["../materials", "Edit materials"], ["../export", "Export"]].map(([to, name]) => <Link key={to} to={`${to}?m=${m.id}`} className="inline-flex min-h-10 items-center rounded border border-line px-3 font-medium hover:border-blue hover:text-blue">{name}</Link>)}</div>}
        </Panel>
        {part && <Part c={part} material={m.manifest.materials.find((x) => x.material_id === part.material_id)?.name} reason={concept?.concept.components.find((x) => x.component_id === part.component_id)?.rationale ?? concept?.concept.elements.find((x) => x.element_id === part.component_id)?.rationale} onClose={() => setSelected(null)} />}
        <Panel title="Layers" side={off.size > 0 && <Button small tone="quiet" onClick={() => setOff(new Set())}>Show all</Button>}>
          <div className="grid grid-cols-2 gap-x-3">{types.map((t) => <Tick key={t} label={word(t)} checked={!off.has(`t:${t}`)} onChange={() => flip(`t:${t}`)} />)}</div>
          {floors.length > 1 && <div className="mt-2 grid grid-cols-2 gap-x-3 border-t border-line pt-2">{floors.map((f) => <Tick key={f} label={nameOf(f)} checked={!off.has(`f:${f}`)} onChange={() => flip(`f:${f}`)} />)}</div>}
          <div className="mt-2 border-t border-line pt-2"><Tick label="Proposed additions" note="Turn off to see only what comes from your drawing" checked={!off.has("o:PROPOSED")} onChange={() => flip("o:PROPOSED")} />
            {parts.some((c) => !c.floor_id) && <Tick label="Around the house" note="Boundary wall, gate, paving and road, for presentation only" checked={!off.has("around")} onChange={() => flip("around")} />}</div>
        </Panel>
        <PartList parts={parts} selected={selected} onSelect={setSelected} />
        {v && v.structural.length > 0 && <Panel title="For the structural engineer"><p className="mb-2 text-sm text-soft">Pointers only. This application makes no statement about safety or building rules.</p><Findings items={v.structural} /></Panel>}
      </div>
    </div>
  );
}

const nameOf = (id: string) => (id === "GROUND" ? floorName(0) : word(id.replaceAll("-", "_")));

function Part({ c, material, reason, onClose }: { c: Component; material?: string; reason?: string; onClose: () => void }) {
  return (
    <Panel title={c.component_id} side={<Button small tone="quiet" onClick={onClose}>Close</Button>}>
      <Facts items={[
        ["Kind", word(c.component_type)], ["Comes from", c.origin_type === "PROPOSED" ? "The design" : c.origin_type === "DERIVED" ? "Worked out from your drawing" : "Your drawing"], ["Source", c.source_id ?? "–"],
        ["Material", material ?? c.material_id], ["Volume", <span className="num" key="v">{c.volume.toFixed(3)} m³</span>],
      ]} />
      {reason && <Note className="mt-3">{reason}</Note>}
    </Panel>
  );
}

function PartList({ parts, selected, onSelect }: { parts: Component[]; selected: string | null; onSelect: (id: string) => void }) {
  const [find, setFind] = useState("");
  const hits = parts.filter((c) => `${c.component_id} ${c.name} ${word(c.component_type)}`.toLowerCase().includes(find.toLowerCase()));
  return (
    <Panel title="Parts">
      <input type="search" aria-label="Find a part" placeholder="Find a part" value={find} onChange={(e) => setFind(e.target.value)} className="mb-2 min-h-9 w-full rounded border border-line px-2.5" />
      <ul className="max-h-64 overflow-y-auto">
        {hits.slice(0, 300).map((c) => <li key={c.component_id}><button type="button" onClick={() => onSelect(c.component_id)} className={cx("flex w-full justify-between gap-3 rounded px-2 py-1 text-left text-sm", c.component_id === selected ? "bg-blue-wash" : "hover:bg-desk")}><span className="truncate">{c.component_id}</span><span className="text-soft">{word(c.component_type)}</span></button></li>)}
      </ul>
    </Panel>
  );
}
