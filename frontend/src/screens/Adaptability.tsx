import { Check as Tickmark, CircleAlert, CircleHelp, Minus } from "lucide-react";
import { useState } from "react";
import { api } from "../api/client";
import { useBuilding, useCanEdit, useSend } from "../api/hooks";
import type { Check, Finding, Gate } from "../api/types";
import { ConceptPicker, Decide, useCurrentConcept } from "../components/Design";
import { Elevation } from "../components/Elevation";
import { Before } from "../components/Shell";
import { Badge, Button, Facts, Loading, Note, Panel, Problem, Screen } from "../components/ui";
import type { Side } from "../lib/elevation";
import { word } from "../lib/words";
import { SideTabs } from "./Concepts";

const VERDICT = {
  APPROVED: ["good", "The design fits the building", "Every mandatory check passed."],
  NEEDS_REVISION: ["warn", "The design needs a correction", "The points below can be corrected without changing the building."],
  REJECTED: ["bad", "The design does not fit the building", "It breaks a confirmed part of the building."],
  INSUFFICIENT_INFORMATION: ["warn", "Information is missing", "The check cannot decide until the points below are answered."],
} as const;

export function Adaptability() {
  const { list, id, pick, detail } = useCurrentConcept();
  const c = detail.data;
  const { data: building } = useBuilding(c?.building_version_id);
  const [side, setSide] = useState<Side>("FRONT");
  const edit = useCanEdit();
  const again = useSend(() => api.post(`/concepts/${id}/adaptability`));
  if (list.data?.length === 0) return <Screen title="Fit check"><Before title="Generate a design first" to="concepts" action="Go to concepts">Each design is checked against the approved building.</Before></Screen>;
  return (
    <Screen title="Fit check" lead="An independent check compares the design with your approved building. The designer has no influence on it." actions={<>
      {list.data && list.data.length > 1 && <ConceptPicker value={id} onChange={pick} items={list.data} />}
      {edit && <Button busy={again.isPending} onClick={() => again.mutate(undefined)}>Check again</Button>}
    </>}>
      <Problem error={detail.error ?? again.error} />
      {!c || !building ? !detail.error && <Loading /> : (
        <div className="grid items-start gap-4 xl:grid-cols-[1fr_440px]">
          <div className="space-y-4">
            {c.report && <Verdict r={c.report} />}
            {c.report && <Checks r={c.report} />}
          </div>
          <div className="space-y-4">
            <Panel title="Drawing and proposal" side={<SideTabs side={side} onChange={setSide} />}>
              <p className="mb-1 text-sm text-soft">Confirmed building</p>
              <Elevation building={building.uabm} side={side} className="max-h-52 w-full" />
              <p className="mt-4 mb-1 text-sm text-soft">Proposal, with the confirmed openings in dashed red</p>
              <Elevation building={building.uabm} design={c.concept} side={side} ghost className="max-h-56 w-full" />
            </Panel>
            <Panel title="Decision"><Decide key={c.id} c={c} /></Panel>
          </div>
        </div>
      )}
    </Screen>
  );
}

/** ``model`` words it for the second check, which measures the finished file. */
export function Verdict({ r, model }: { r: Gate; model?: boolean }) {
  const [tone, title, text] = VERDICT[r.outcome];
  return <Note tone={tone} title={model && r.outcome === "APPROVED" ? "The finished model matches your drawing" : title}>{text} <span className="text-soft">Diagnostic score <span className="num">{r.score.toFixed(0)}</span> of 100. The score never decides the result.</span></Note>;
}

export function Checks({ r }: { r: Gate }) {
  const order = { FAIL: 0, INSUFFICIENT: 1, PASS: 2, NOT_APPLICABLE: 3 };
  return (
    <Panel title={`${r.checks.filter((c) => c.status === "PASS").length} of ${r.checks.filter((c) => c.status !== "NOT_APPLICABLE").length} checks passed`}>
      <ul className="-my-1 divide-y divide-line">{[...r.checks].sort((a, b) => order[a.status] - order[b.status]).map((c) => <Line key={c.check_id} c={c} />)}</ul>
      {Object.keys(r.tolerances).length > 0 && <details className="mt-3 border-t border-line pt-3 text-sm"><summary className="text-soft">Tolerances used</summary><div className="mt-2"><Facts items={Object.entries(r.tolerances).map(([k, v]) => [word(k), <span className="num" key={k}>{v}</span>])} /></div></details>}
    </Panel>
  );
}

const SIGN = { PASS: [Tickmark, "text-good", "Passed"], FAIL: [CircleAlert, "text-bad", "Failed"], INSUFFICIENT: [CircleHelp, "text-warn", "Information missing"], NOT_APPLICABLE: [Minus, "text-soft", "Does not apply"] } as const;

function Line({ c }: { c: Check }) {
  const [Icon, tone, name] = SIGN[c.status];
  const body = c.findings.length > 0 || Object.keys(c.measurements).length > 0;
  return (
    <li className="py-1">
      <details open={c.status === "FAIL" || c.status === "INSUFFICIENT"} className="group">
        <summary className={`flex list-none items-center gap-3 rounded px-1 py-1.5 ${body ? "hover:bg-desk" : "cursor-default"}`}>
          <Icon size={18} className={tone} aria-label={name} /><span className="flex-1 font-medium">{c.title}</span>
          {!c.mandatory && <span className="text-sm text-soft">Advice only</span>}
          {c.findings.length > 0 && <Badge state={c.status}>{c.findings.length === 1 ? "1 remark" : `${c.findings.length} remarks`}</Badge>}
        </summary>
        {body && <div className="pr-1 pb-2 pl-9">
          <Findings items={c.findings} />
          {Object.keys(c.measurements).length > 0 && <p className="num mt-1 text-sm text-soft">{Object.entries(c.measurements).map(([k, v]) => `${word(k).toLowerCase()} ${Number.isInteger(v) ? v : v.toFixed(4)}`).join(", ")}</p>}
        </div>}
      </details>
    </li>
  );
}

const show = (v: unknown) => (typeof v === "number" ? String(Math.round(v * 1e4) / 1e4) : typeof v === "string" ? v : JSON.stringify(v));

export function Findings({ items }: { items: Finding[] }) {
  return (
    <ul className="space-y-1.5">
      {items.map((f, i) => (
        <li key={i}>{f.message}
          {(f.expected != null || f.actual != null) && <span className="num block text-sm text-soft">{f.expected != null && `drawing ${show(f.expected)}`}{f.expected != null && f.actual != null && ", "}{f.actual != null && `design ${show(f.actual)}`}{f.tolerance != null && `, allowed ${f.tolerance}`}</span>}
        </li>
      ))}
    </ul>
  );
}
