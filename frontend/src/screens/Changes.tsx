import { useMemo, useState } from "react";
import { api } from "../api/client";
import { isBusy, useBuilding, useCanEdit, useConcept, useConcepts, useJobs, useModels, useModel, useRevisions, useSend } from "../api/hooks";
import type { Concept, Revision } from "../api/types";
import { Elevation } from "../components/Elevation";
import { ModelViewer, type Tint } from "../components/ModelViewer";
import { Before, JobLine } from "../components/Shell";
import { Badge, Button, cx, Dialog, Issues, Loading, Note, Panel, Problem, Screen, Select, Tick } from "../components/ui";
import { plural, when, word } from "../lib/words";
import { SideTabs } from "./Concepts";
import type { Side } from "../lib/elevation";

const IDEAS = ["Paint the front white", "Use brick on the left side", "Make the parapet 0.9 m high", "Remove the sunshades", "Use dark grey window frames"];

export function Changes() {
  const concepts = useConcepts();
  const revisions = useRevisions();
  useJobs();
  const edit = useCanEdit();
  const now = concepts.data?.find((c) => c.status === "APPROVED" && c.building_current);
  const [text, setText] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const [back, setBack] = useState(false);
  const send = useSend(() => api.post<Revision>("/revisions", { concept_id: now!.id, text }), (r) => { setText(""); setOpen(r.id); });
  const list = revisions.data ?? [];
  const shown = list.find((r) => r.id === open) ?? list.find((r) => r.status === "READY") ?? list[0];
  if (concepts.isPending || revisions.isPending) return <Screen title="Changes"><Loading /></Screen>;
  if (!now && !list.length) return <Screen title="Changes"><Before title="Approve a design first" to="concepts" action="Go to concepts">Then you can describe what should change, in your own words.</Before></Screen>;
  const waiting = list.some((r) => r.status === "READY" || isBusy(r.job));
  const earlier = ancestors(now, concepts.data ?? []);
  return (
    <Screen title="Changes" lead="Describe a change. You see exactly which parts it touches before anything is accepted." actions={edit && earlier.length > 0 && <Button onClick={() => setBack(true)} disabled={waiting}>Go back to an earlier version</Button>}>
      <div className="grid items-start gap-4 xl:grid-cols-[380px_1fr]">
        <div className="space-y-4">
          {edit && now && (
            <Panel title={`Change version ${now.version}`}>
              <form onSubmit={(e) => { e.preventDefault(); send.mutate(undefined); }}>
                <label htmlFor="change" className="sr-only">What should change?</label>
                <textarea id="change" rows={4} value={text} onChange={(e) => setText(e.target.value)} maxLength={2000} placeholder="Paint the front white and remove the sunshades" className="w-full rounded border border-line px-2.5 py-2" />
                <div className="mt-2 flex flex-wrap gap-1.5">{IDEAS.map((i) => <button key={i} type="button" onClick={() => setText(text ? `${text.replace(/\.?\s*$/, ".")} ${i}` : i)} className="rounded border border-line px-2 py-1 text-sm hover:border-blue hover:text-blue">{i}</button>)}</div>
                <Problem error={send.error} className="mt-3" />
                <Button type="submit" tone="main" className="mt-3" disabled={!text.trim() || waiting} busy={send.isPending}>Prepare change</Button>
                {waiting && <p className="mt-2 text-sm text-soft">Decide on the open change first.</p>}
              </form>
              <p className="mt-3 border-t border-line pt-3 text-sm text-soft">Walls, floors and openings come from your drawing. Correct them under Geometry.</p>
            </Panel>
          )}
          {list.length > 0 && (
            <Panel title="History">
              <ul className="-mx-2 -my-1">
                {list.map((r) => (
                  <li key={r.id}><button type="button" onClick={() => setOpen(r.id)} className={cx("w-full rounded px-2 py-2 text-left", r.id === shown?.id ? "bg-blue-wash" : "hover:bg-desk")}>
                    <span className="flex items-start justify-between gap-2"><span className="line-clamp-2">{r.change_request}</span><Badge state={isBusy(r.job) ? "RUNNING" : r.status} /></span>
                    <span className="text-sm text-soft">v{r.parent_number}{r.result_number ? ` to v${r.result_number}` : ""}, {when(r.created_at)}</span>
                  </button></li>
                ))}
              </ul>
            </Panel>
          )}
        </div>
        {shown ? <Impact key={shown.id} r={shown} edit={edit} /> : <Note>No changes yet. Try one of the examples.</Note>}
      </div>
      <Dialog title="Go back to an earlier version" open={back} onClose={() => setBack(false)}>{now && <Back now={now} earlier={earlier} done={(id) => { setBack(false); setOpen(id); }} />}</Dialog>
    </Screen>
  );
}

function ancestors(c: Concept | undefined, all: Concept[]): Concept[] {
  const out: Concept[] = [];
  for (let p = all.find((x) => x.id === c?.parent_id); p; p = all.find((x) => x.id === p!.parent_id)) if (p.status === "APPROVED") out.push(p);
  return out;
}

function Back({ now, earlier, done }: { now: Concept; earlier: Concept[]; done: (id: string) => void }) {
  const [target, setTarget] = useState(earlier[0]?.id);
  const send = useSend(() => api.post<Revision>("/revisions/rollback", { concept_id: now.id, target_id: target }), (r) => done(r.id));
  return (
    <div className="space-y-4">
      <p>This makes a new version that is the same as the one you choose. Nothing in between is lost.</p>
      <Select label="Version" value={target} onChange={(e) => setTarget(e.target.value)} options={earlier.map((c) => ({ value: c.id, label: `Version ${c.version}, ${when(c.created_at)}` }))} />
      <Problem error={send.error} />
      <Button tone="main" busy={send.isPending} onClick={() => send.mutate(undefined)}>Prepare version</Button>
    </div>
  );
}

function Impact({ r, edit }: { r: Revision; edit: boolean }) {
  const parent = useConcept(r.parent_id);
  const result = useConcept(r.result_id);
  const building = useBuilding(parent.data?.building_version_id);
  const models = useModels();
  // Shown on the finished model of the new version, or else on the model it starts from.
  const after = models.data?.find((m) => m.concept_id === r.result_id && m.status === "VALIDATED");
  const { data: model } = useModel((after ?? models.data?.find((m) => m.concept_id === r.parent_id && m.status === "VALIDATED"))?.id);
  const [side, setSide] = useState<Side>("FRONT");
  const [ticked, setTicked] = useState<Set<string>>(new Set());
  const accept = useSend(() => api.post(`/revisions/${r.id}/accept`, { accepted_assumptions: [...ticked] }));
  const discard = useSend(() => api.post(`/revisions/${r.id}/discard`));
  const i = r.impact;
  const tints = useMemo(() => {
    const t: Record<string, Tint> = {};
    for (const [k, ids] of [["changed", i?.changed], ["removed", i?.removed], ["added", i?.added]] as const) for (const id of ids ?? []) t[id] = k;
    return t;
  }, [i]);
  const open = result.data?.concept.assumptions.filter((a) => a.critical && a.approval_status === "PENDING") ?? [];
  const ready = r.status === "READY" && r.job?.waiting_for === "revision_review";
  return (
    <div className="space-y-4">
      <Panel title={r.change_request} side={<Badge state={isBusy(r.job) ? "RUNNING" : r.status} />}>
        {isBusy(r.job) && r.job && <JobLine job={r.job} />}
        {r.job?.status === "FAILED" && <Note tone="bad" title={r.job.error ?? "This change stopped"}><Issues items={r.job.issues} /></Note>}
        {r.summary.length > 0 && <><h3 className="font-medium">{r.status === "ACCEPTED" ? "What was done" : r.status === "DISCARDED" ? "What was proposed" : "What will be done"}</h3><ul className="mt-1 list-disc pl-5">{r.summary.map((s, n) => <li key={n}>{s}</li>)}</ul></>}
        {[...r.refused, ...r.not_understood].length > 0 && r.job?.status !== "FAILED" && <Note tone="warn" title="Left out" className="mt-3"><ul className="list-disc pl-5">{r.refused.map((s, n) => <li key={n}>{s}</li>)}{r.not_understood.map((s, n) => <li key={`n${n}`}>Not understood: {s}</li>)}</ul></Note>}
        {i && (
          <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
            {([["Changed", i.changed.length, "text-[#8f5600]"], ["Added", i.added.length, "text-good"], ["Removed", i.removed.length, "text-bad"], ["Exactly the same", i.unchanged_count, "text-ink"]] as const).map(([name, n, tone]) => (
              <div key={name} className="rounded border border-line px-3 py-2"><span className={cx("num block text-2xl font-medium", tone)}>{n}</span><span className="text-sm text-soft">{name}</span></div>
            ))}
          </div>
        )}
        {i && i.unexpected.length > 0 && <Note tone="warn" title={`${plural(i.unexpected.length, "part")} changed as a side effect`} className="mt-3">{i.unexpected.slice(0, 12).join(", ")}</Note>}
        {ready && edit && (
          <div className="mt-4 space-y-3 border-t border-line pt-4">
            {open.map((a) => <Tick key={a.assumption_id} label={a.statement} checked={ticked.has(a.assumption_id)} onChange={(e) => { const n = new Set(ticked); if (e.target.checked) n.add(a.assumption_id); else n.delete(a.assumption_id); setTicked(n); }} />)}
            <Problem error={accept.error ?? discard.error} />
            <div className="flex gap-2"><Button tone="main" busy={accept.isPending} disabled={open.some((a) => !ticked.has(a.assumption_id))} onClick={() => accept.mutate(undefined)}>Accept and build</Button><Button tone="danger" busy={discard.isPending} onClick={() => discard.mutate(undefined)}>Discard</Button></div>
          </div>
        )}
      </Panel>
      {result.data && parent.data && building.data && (
        <Panel title="Before and after" side={<SideTabs side={side} onChange={setSide} />}>
          <div className="grid items-end gap-5 md:grid-cols-2">
            {[[`Version ${r.parent_number}`, parent.data], [`Version ${r.result_number}`, result.data]].map(([name, c]) => (
              <figure key={name as string}><Elevation building={building.data.uabm} design={(c as typeof parent.data)!.concept} side={side} className="max-h-60 w-full" /><figcaption className="mt-1 text-sm text-soft">{name as string}</figcaption></figure>
            ))}
          </div>
        </Panel>
      )}
      {model && i && (
        <Panel title={`Touched parts on model ${model.version}`} side={<span className="flex gap-3 text-sm">{[["Changed", "#d98a00"], ["Added", "#1f7a4d"], ["Removed", "#c2352a"]].map(([n, c]) => <span key={n} className="flex items-center gap-1.5"><span className="size-3 rounded-sm" style={{ background: c }} />{n}</span>)}</span>}>
          <ModelViewer modelId={model.id} components={model.manifest.components} tints={tints} front={model.manifest.front_direction} className="h-[440px]" />
          <details className="mt-3"><summary className="text-soft">List of parts</summary><ul className="mt-2 columns-2 text-sm">{Object.entries(tints).map(([id, k]) => <li key={id}>{id} <span className="text-soft">{word(k).toLowerCase()}</span></li>)}</ul></details>
        </Panel>
      )}
    </div>
  );
}

