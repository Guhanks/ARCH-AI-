import { Download } from "lucide-react";
import { useState } from "react";
import { api } from "../api/client";
import { isBusy, useBlob, useBlobUrl, useCanEdit, useJobs, useModel, useRenders, useSend } from "../api/hooks";
import { save } from "../api/client";
import type { Render } from "../api/types";
import { ModelPicker, useCurrentModel } from "../components/Design";
import { Before, JobState } from "../components/Shell";
import { Badge, Button, Dialog, Empty, Loading, Note, Panel, Problem, Screen, Select, Tick } from "../components/ui";
import { when, word } from "../lib/words";

const VIEWS = ["street", "perspective_front", "front", "left", "right", "rear", "perspective_rear", "aerial"];
const QUALITY = [["DRAFT", "Draft, seconds a view"], ["STANDARD", "Standard, about a minute a view"], ["HIGH", "High, several minutes a view"]];
const LIGHT = ["EVENING", "DAY", "GOLDEN_HOUR", "OVERCAST"];

export function Renders() {
  const model = useCurrentModel();
  const { data: m } = useModel(model.id);
  const renders = useRenders();
  const jobs = useJobs();
  const edit = useCanEdit();
  const [views, setViews] = useState(["street", "perspective_front"]);
  const [large, setLarge] = useState<{ id: string; name: string } | null>(null);
  const start = useSend((body: object) => api.post<Render>(`/models/${model.id}/render`, body));
  if (model.list.data?.length === 0) return <Screen title="Renders"><Before title="Build the 3D model first" to="model" action="Go to the 3D model">Only a model that passed validation can be rendered.</Before></Screen>;
  const list = renders.data?.filter((r) => r.model_id === model.id) ?? [];
  const released = model.current?.status === "VALIDATED";
  const sunny = m?.manifest.north_angle != null;
  return (
    <Screen title="Renders" lead="Rendered from the exact model file that passed validation. Every image is checked against it afterwards." actions={<ModelPicker model={model} />}>
      <div className="grid items-start gap-4 xl:grid-cols-[320px_1fr]">
        {edit && <Panel title="New render">
          <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); const f = new FormData(e.currentTarget); start.mutate({ views: VIEWS.filter((v) => views.includes(v)), quality: f.get("quality"), lighting: f.get("lighting"), surroundings: f.get("surroundings") === "on" }); }}>
            <fieldset><legend className="mb-1 text-sm font-medium">Views</legend>{VIEWS.map((v) => <Tick key={v} label={word(v)} checked={views.includes(v)} onChange={(e) => setViews(e.target.checked ? [...views, v] : views.filter((x) => x !== v))} />)}</fieldset>
            <Select label="Quality" name="quality" defaultValue="STANDARD" options={QUALITY.map(([value, label]) => ({ value, label }))} />
            <Select label="Light" name="lighting" options={LIGHT.map((value) => ({ value, label: word(value) }))} />
            <Tick name="surroundings" defaultChecked label="Plants and a real sky" note="In the views from the street, in perspective and from above. Elevations show the building alone." />
            {!sunny && <p className="text-sm text-soft">North is not known, so the sun position is for looks only.</p>}
            <Problem error={start.error} />
            <Button type="submit" tone="main" className="w-full" disabled={!views.length || !released} busy={start.isPending}>Render</Button>
            {!released && model.current && <p className="text-sm text-warn">This model was not released, so it cannot be rendered.</p>}
          </form>
        </Panel>}
        <div className="space-y-4">
          <Problem error={renders.error} />
          {renders.isPending && <Loading />}
          {renders.data && !list.length && <Empty title="No renders of this model yet">The view from the street in evening light is the one to show a client. Choose draft quality for a first look.</Empty>}
          {list.map((r) => {
            const job = jobs.data?.find((j) => j.job_id === r.job_id);
            return (
              <Panel key={r.id} title={`${word(r.quality)}, ${word(r.lighting).toLowerCase()}`} side={<span className="flex items-center gap-3 text-sm text-soft">{when(r.created_at)}<Badge state={r.status} /></span>}>
                <JobState job={isBusy(job) || job?.status === "FAILED" ? job : undefined} className="mb-3" />
                <div className="grid gap-3 sm:grid-cols-2 2xl:grid-cols-3">{r.assets.map((a) => <Picture key={a.id} id={a.id} name={word(a.view_type)} ratio={a.width / a.height} onOpen={() => setLarge({ id: a.id, name: word(a.view_type) })} />)}</div>
                {r.visual && r.visual.findings.length > 0 && <Note tone={r.visual.passed ? "warn" : "bad"} title="Image check" className="mt-3"><ul className="list-disc pl-5">{r.visual.findings.map((f, i) => <li key={i}>{word(f.view)}: {f.message}</li>)}</ul></Note>}
                {r.visual?.passed && !r.visual.findings.length && <p className="mt-3 text-sm text-soft">Each image was compared with the model outline and its materials.</p>}
              </Panel>
            );
          })}
        </div>
      </div>
      <Dialog title={large?.name ?? ""} wide open={!!large} onClose={() => setLarge(null)}>{large && <Large id={large.id} name={large.name} />}</Dialog>
    </Screen>
  );
}

function Picture({ id, name, ratio, onOpen }: { id: string; name: string; ratio: number; onOpen: () => void }) {
  const url = useBlobUrl(`/renders/${id}/image`);
  return (
    <figure>
      <button type="button" onClick={onOpen} className="block w-full overflow-hidden rounded border border-line bg-desk hover:border-blue" style={{ aspectRatio: ratio }} aria-label={`Enlarge ${name}`}>{url && <img src={url} alt={`${name} of the building`} className="size-full object-cover" />}</button>
      <figcaption className="mt-1 text-sm text-soft">{name}</figcaption>
    </figure>
  );
}

function Large({ id, name }: { id: string; name: string }) {
  const { data } = useBlob(`/renders/${id}/image`);
  const url = useBlobUrl(`/renders/${id}/image`);
  return <><img src={url} alt={`${name} of the building`} className="max-h-[72vh] w-full rounded object-contain" />{data && <Button className="mt-4" onClick={() => save(data, `${name.toLowerCase().replaceAll(" ", "-")}.png`)}><Download size={16} />Save image</Button>}</>;
}
