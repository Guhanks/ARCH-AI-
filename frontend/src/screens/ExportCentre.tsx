import { Check, Download, Minus } from "lucide-react";
import { useState } from "react";
import { api } from "../api/client";
import { isBusy, useCanEdit, useExports, useJobs, useRenders, useSend } from "../api/hooks";
import type { Export } from "../api/types";
import { ModelPicker, useCurrentModel } from "../components/Design";
import { Before, JobState } from "../components/Shell";
import { Badge, Button, Empty, Loading, Note, Panel, Problem, Screen, Tick } from "../components/ui";
import { size, when } from "../lib/words";

const FORMATS = [
  ["SKP", "SketchUp (.skp)", "Groups, tags and materials. Read back with an independent reader, not opened in SketchUp itself."],
  ["IFC", "IFC4 (.ifc)", "For Revit, ArchiCAD and other BIM software"],
  ["DAE", "COLLADA (.dae)", "Older exchange format, also opens in SketchUp"],
  ["GLB", "glTF (.glb)", "For viewers, web and presentations"],
  ["BLEND", "Blender (.blend)", "The scene used for the renders"],
] as const;

export function ExportCentre() {
  const model = useCurrentModel();
  const exports = useExports();
  const renders = useRenders();
  const jobs = useJobs();
  const edit = useCanEdit();
  const [formats, setFormats] = useState<string[]>(["SKP", "IFC", "DAE", "GLB"]);
  const start = useSend(() => api.post<Export>(`/models/${model.id}/export`, { formats }));
  if (model.list.data?.length === 0) return <Screen title="Export"><Before title="Build the 3D model first" to="model" action="Go to the 3D model">Only a model that passed validation can be exported.</Before></Screen>;
  const released = model.current?.status === "VALIDATED";
  const rendered = renders.data?.some((r) => r.model_id === model.id && r.status === "SUCCEEDED");
  return (
    <Screen title="Export" lead="One ZIP file with the model, its textures and images, the reports and a list of every file." actions={<ModelPicker model={model} />}>
      <div className="grid items-start gap-4 xl:grid-cols-[420px_1fr]">
        {edit && <Panel title="New package">
          <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); start.mutate(undefined); }}>
            <fieldset><legend className="sr-only">File formats</legend>
              {FORMATS.map(([f, name, note]) => <Tick key={f} label={name} note={f === "BLEND" && !rendered ? "Render at least one view first" : note} disabled={f === "BLEND" && !rendered} checked={formats.includes(f)} onChange={(e) => setFormats(e.target.checked ? [...formats, f] : formats.filter((x) => x !== f))} />)}
            </fieldset>
            {!rendered && <p className="text-sm text-soft">There are no renders of this model yet, so the package will not contain images.</p>}
            <Problem error={start.error} />
            <Button type="submit" tone="main" disabled={!formats.length || !released} busy={start.isPending}>Release and pack</Button>
            {!released && model.current && <p className="text-sm text-warn">This model did not pass validation, so it cannot be exported.</p>}
          </form>
        </Panel>}
        <div className="space-y-4">
          <Note title="Before you use these files">Exports are design proposals. They have not been checked for structural safety, building rules or permits.</Note>
          <Problem error={exports.error} />
          {exports.isPending && <Loading />}
          {exports.data?.length === 0 && <Empty title="Nothing exported yet">Choose the formats you need, then pack them.</Empty>}
          {exports.data?.map((x) => {
            const job = jobs.data?.find((j) => j.job_id === x.job_id);
            return <Package key={x.id} x={x}><JobState job={isBusy(job) || job?.status === "FAILED" ? job : undefined} className="mb-3" /></Package>;
          })}
        </div>
      </div>
    </Screen>
  );
}

function Package({ x, children }: { x: Export; children: React.ReactNode }) {
  const get = useSend(() => api.download(`/exports/${x.id}/download`, "exterior.zip"));
  return (
    <Panel title={`Model ${x.model_version}: ${x.formats.join(", ")}`} side={<span className="flex items-center gap-3 text-sm text-soft">{when(x.created_at)}<Badge state={x.status} /></span>}>
      {children}
      <Problem error={get.error} />
      {x.status === "SUCCEEDED" && <Button tone="main" busy={get.isPending} onClick={() => get.mutate(undefined)}><Download size={16} />Download, {size(x.size)}</Button>}
      {x.manifest && (
        <details className="mt-3"><summary className="text-soft">{x.manifest.files.length} files, how each was checked</summary>
          <div className="mt-2 overflow-x-auto"><table className="w-full min-w-[560px] text-left text-sm"><thead className="text-soft"><tr><th className="py-1 pr-3 font-medium">File</th><th className="py-1 pr-3 font-medium">Size</th><th className="py-1 font-medium">Check</th></tr></thead>
            <tbody className="divide-y divide-line">{x.manifest.files.map((f) => <tr key={f.path}><td className="py-1.5 pr-3">{f.path}</td><td className="num py-1.5 pr-3 whitespace-nowrap">{size(f.size)}</td><td className="py-1.5"><span className="flex items-start gap-1.5">{f.verified ? <Check size={15} className="mt-0.5 shrink-0 text-good" aria-label="checked" /> : <Minus size={15} className="mt-0.5 shrink-0 text-soft" aria-label="not checked" />}{f.verification || "Checksum only"}</span></td></tr>)}</tbody></table></div>
          {x.manifest.notes.length > 0 && <ul className="mt-3 list-disc pl-5 text-sm">{x.manifest.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>}
        </details>
      )}
    </Panel>
  );
}
