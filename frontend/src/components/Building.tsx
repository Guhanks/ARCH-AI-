import { useState } from "react";
import { Link, useLocation, useSearchParams } from "react-router";
import { api } from "../api/client";
import { isBusy, useBuilding, useBuildings, useCanEdit, useJobOf, useSend } from "../api/hooks";
import type { BuildingDetail } from "../api/types";
import { word } from "../lib/words";
import { Before, JobState } from "./Shell";
import { Badge, Button, Dialog, Loading, Problem, Screen, Select } from "./ui";

/** The building being worked on: the newest version, or the one picked with ``?v=``. */
export function useCurrentBuilding() {
  const [params] = useSearchParams();
  const list = useBuildings();
  const id = params.get("v") ?? list.data?.[0]?.id;
  return { list, detail: useBuilding(id) };
}

const SCREEN_OF = (code: string) =>
  code.startsWith("NORTH") || code.startsWith("FRONT") ? ["orientation", "Set orientation"] : code === "HEIGHT_UNKNOWN" ? ["heights", "Set heights"] : ["geometry", "Check geometry"];

/** Wraps the three building screens: version, what is still open, and approval. */
export function BuildingScreen({ title, lead, children }: { title: string; lead: string; children: (b: BuildingDetail) => React.ReactNode }) {
  const { list, detail } = useCurrentBuilding();
  const [params, setParams] = useSearchParams();
  const edit = useCanEdit();
  const job = useJobOf("building");
  const [asking, setAsking] = useState(false);
  const approve = useSend((b: BuildingDetail) => api.post<BuildingDetail>(`/buildings/${b.id}/approve`), () => setAsking(false));
  const b = detail.data;
  const newest = list.data?.[0];
  const here = useLocation().pathname.split("/").at(-1);

  if (list.data?.length === 0)
    return (
      <Screen title={title}>
        <JobState job={job} className="mb-4" />
        {!isBusy(job) && <Before title="The plan has not been rebuilt yet" to="review" action="Go to drawing review">Confirm the drawings, then choose "Rebuild the plan".</Before>}
      </Screen>
    );
  // What still has to be filled in elsewhere, in the order of the menu.
  const open = new Map((b?.blockers ?? []).map((i) => SCREEN_OF(i.code) as [string, string]));
  const kinds = ["geometry", "orientation", "heights"].filter((k) => k !== here && open.has(k)).map((k) => [k, open.get(k)!]);
  const accepted = b?.uabm.issues.filter((i) => i.needs_user) ?? [];
  return (
    <Screen
      title={title} lead={lead}
      actions={b && <>
        {list.data!.length > 1 && (
          <Select hideLabel label="Building version" value={b.id} onChange={(e) => setParams(e.target.value === newest?.id ? {} : { ...Object.fromEntries(params), v: e.target.value })}
            options={list.data!.map((v) => ({ value: v.id, label: `Version ${v.version}, ${word(v.status).toLowerCase()}` }))} />
        )}
        {list.data!.length === 1 && <Badge state={b.status}>{`Version ${b.version}, ${word(b.status).toLowerCase()}`}</Badge>}
        {b.status === "DRAFT" && edit && (b.blockers.length === 0
          ? <Button tone="main" onClick={() => setAsking(true)}>Approve building</Button>
          : kinds.map(([to, name]) => <Link key={to} to={`../${to}`} className="inline-flex min-h-10 items-center gap-2 rounded border border-warn/40 bg-warn-wash px-3 text-warn hover:border-warn">{name}</Link>))}
        {b.status === "APPROVED" && <Link to="../concepts" className="inline-flex min-h-10 items-center rounded bg-blue px-4 font-medium text-white hover:bg-blue-dark">Design the exterior</Link>}
      </>}
    >
      <JobState job={isBusy(job) || job?.status === "FAILED" ? job : undefined} className="mb-4" />
      <Problem error={list.error ?? detail.error} />
      {b ? children(b) : !detail.error && <Loading />}
      {b && (
        <Dialog title="Approve this building" open={asking} onClose={() => setAsking(false)}>
          <p>All designs will be based on version {b.version}. It can no longer be changed; a later correction makes a new version.</p>
          {accepted.length > 0 && (
            <div className="mt-3"><p className="font-medium">You also accept these remarks:</p><ul className="mt-1 list-disc pl-5">{accepted.slice(0, 8).map((i, n) => <li key={n}>{i.message}</li>)}</ul></div>
          )}
          <Problem error={approve.error} className="mt-3" />
          <div className="mt-5 flex justify-end gap-2"><Button onClick={() => setAsking(false)}>Not yet</Button><Button tone="main" busy={approve.isPending} onClick={() => approve.mutate(b)}>Approve building</Button></div>
        </Dialog>
      )}
    </Screen>
  );
}
