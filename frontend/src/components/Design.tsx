import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { api } from "../api/client";
import { useCanEdit, useConcept, useConcepts, useModels, useSend } from "../api/hooks";
import type { Concept, ConceptDetail } from "../api/types";
import { word } from "../lib/words";
import { Badge, Button, Note, Problem, Select, Tick } from "./ui";

/** The design being looked at: ``?c=``, else the newest approved one for the current building. */
export function useCurrentConcept() {
  const [params, setParams] = useSearchParams();
  const list = useConcepts();
  const all = list.data ?? [];
  const id = params.get("c") ?? (all.find((c) => c.status === "APPROVED" && c.building_current) ?? all.find((c) => c.building_current) ?? all[0])?.id;
  const pick = (c: string) => setParams({ ...Object.fromEntries(params), c }, { replace: true });
  return { list, id, pick, detail: useConcept(id) };
}

/** The model being looked at: ``?m=``, else the newest one that passed. */
export function useCurrentModel() {
  const [params, setParams] = useSearchParams();
  const list = useModels();
  const all = list.data ?? [];
  const id = params.get("m") ?? (all.find((m) => m.status === "VALIDATED") ?? all[0])?.id;
  const pick = (m: string) => setParams({ ...Object.fromEntries(params), m }, { replace: true });
  return { list, id, pick, current: all.find((m) => m.id === id) };
}

export function ModelPicker({ model }: { model: ReturnType<typeof useCurrentModel> }) {
  const all = model.list.data ?? [];
  if (all.length < 2) return null;
  return <Select hideLabel label="Model version" value={model.id} onChange={(e) => model.pick(e.target.value)} options={all.map((m) => ({ value: m.id, label: `Model ${m.version}, ${m.concept_name}${m.status === "VALIDATED" ? "" : ", not released"}` }))} />;
}

export function ConceptPicker({ value, onChange, items }: { value?: string; onChange: (id: string) => void; items: Concept[] }) {
  return <Select hideLabel label="Design" value={value} onChange={(e) => onChange(e.target.value)} options={items.map((c) => ({ value: c.id, label: `v${c.version} ${c.name}, ${word(c.status).toLowerCase()}` }))} />;
}

export function Swatches({ colors }: { colors: string[] }) {
  return <span className="flex" aria-hidden>{colors.map((c, i) => <span key={i} className="-ml-1 size-5 rounded-full border-2 border-white shadow-[0_0_0_1px_#d5dce1] first:ml-0" style={{ background: c }} />)}</span>;
}

/** Accept the assumptions a design makes, then approve or reject it. */
export function Decide({ c }: { c: ConceptDetail }) {
  const edit = useCanEdit();
  const open = useMemo(() => c.concept.assumptions.filter((a) => a.approval_status === "PENDING"), [c]);
  const [ticked, setTicked] = useState<Set<string>>(new Set());
  const approve = useSend(() => api.post(`/concepts/${c.id}/approve`, { accepted_assumptions: [...ticked] }));
  const reject = useSend(() => api.post(`/concepts/${c.id}/reject`));
  if (c.status !== "PROPOSED") return <p className="flex items-center gap-2"><Badge state={c.status} />{c.status === "APPROVED" && <Link to={`../model?c=${c.id}`} className="text-blue underline">Go to the 3D model</Link>}</p>;
  if (c.parent_id) return <Note title="This is a proposed change" action={<Link to="../changes" className="font-medium text-blue underline">Decide there</Link>} />;
  if (!c.building_current) return <Note tone="warn" title="Made for an earlier version of the building">Generate designs for the current version instead.</Note>;
  const critical = open.filter((a) => a.critical);
  const waiting = critical.filter((a) => !ticked.has(a.assumption_id));
  return (
    <div className="space-y-3">
      {open.length > 0 && (
        <fieldset disabled={!edit}>
          <legend className="font-medium">This design assumes</legend>
          {open.map((a) => (
            <Tick key={a.assumption_id} label={a.statement} note={a.critical ? undefined : "Optional"} checked={ticked.has(a.assumption_id)}
              onChange={(e) => { const next = new Set(ticked); if (e.target.checked) next.add(a.assumption_id); else next.delete(a.assumption_id); setTicked(next); }} />
          ))}
        </fieldset>
      )}
      <Problem error={approve.error ?? reject.error} />
      {edit && (
        <div className="flex flex-wrap items-center gap-2">
          <Button tone="main" disabled={c.outcome !== "APPROVED" || waiting.length > 0} busy={approve.isPending} onClick={() => approve.mutate(undefined)}>Approve this design</Button>
          <Button tone="danger" busy={reject.isPending} onClick={() => reject.mutate(undefined)}>Reject</Button>
          {waiting.length > 0 && c.outcome === "APPROVED" && <span className="text-sm text-soft">Accept the assumptions to continue.</span>}
        </div>
      )}
    </div>
  );
}
