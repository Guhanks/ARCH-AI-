import { useMutation, useQuery } from "@tanstack/react-query";
import { FolderPlus } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { api } from "../api/client";
import { isBusy } from "../api/hooks";
import type { Project, ProjectCard } from "../api/types";
import { JobLine, TopBar } from "../components/Shell";
import { Badge, Button, Dialog, Empty, Field, Loading, Problem, Screen, Select } from "../components/ui";
import { when } from "../lib/words";

const STEP: Record<string, [string, string]> = {
  drawings: ["Drawings", "drawings"], review: ["Drawing review", "review"], geometry: ["Geometry", "geometry"], orientation: ["Orientation", "orientation"],
  heights: ["Heights and site", "heights"], concepts: ["Exterior concepts", "concepts"], adaptability: ["Fit check", "adaptability"],
  model: ["3D model", "model"], renders: ["Renders", "renders"], export: ["Export", "export"],
};
const TYPES = ["House", "Villa", "Apartment building", "Mixed use", "Commercial", "Other"];

export function Dashboard() {
  const [archived, setArchived] = useState(false);
  const [making, setMaking] = useState(false);
  const list = useQuery({
    queryKey: ["projects", archived], queryFn: () => api.get<ProjectCard[]>(`/projects?status=${archived ? "ARCHIVED" : "ACTIVE"}`),
    refetchInterval: (q) => (q.state.data?.some((p) => isBusy(p.open_job)) ? 3000 : 30_000),
  });
  return (
    <>
      <TopBar />
      <Screen title={archived ? "Archived projects" : "Projects"} actions={<>
        <Button tone="quiet" onClick={() => setArchived(!archived)}>{archived ? "Show active" : "Show archived"}</Button>
        <Button tone="main" onClick={() => setMaking(true)}><FolderPlus size={17} />New project</Button>
      </>}>
        <Problem error={list.error} />
        {list.isPending && <Loading />}
        {list.data?.length === 0 && (archived ? <Empty title="Nothing is archived" /> : (
          <Empty title="Start with a floor plan" action={<Button tone="main" onClick={() => setMaking(true)}>New project</Button>}>Create a project, then upload a DXF file or a PDF exported from AutoCAD.</Empty>
        ))}
        <ul className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{list.data?.map((p) => <Card key={p.id} p={p} />)}</ul>
      </Screen>
      <Dialog title="New project" open={making} onClose={() => setMaking(false)}><NewProject /></Dialog>
    </>
  );
}

function Card({ p }: { p: ProjectCard }) {
  const [name, to] = STEP[p.current_step] ?? ["Drawings", "drawings"];
  return (
    <li className="flex flex-col rounded-md border border-line bg-sheet p-4 focus-within:border-blue hover:border-blue">
      <div className="flex items-start justify-between gap-3">
        <h2 className="text-lg font-semibold"><Link to={`/projects/${p.id}/${to}`} className="hover:text-blue">{p.name}</Link></h2>
        {p.done_steps === p.total_steps && <Badge state="APPROVED">Complete</Badge>}
      </div>
      <p className="text-sm text-soft">{p.type ?? "No type set"}, changed {when(p.updated_at)}</p>
      <div className="mt-4 flex gap-1" role="img" aria-label={`${p.done_steps} of ${p.total_steps} steps done`}>
        {Array.from({ length: p.total_steps }, (_, i) => <span key={i} className={`h-1.5 flex-1 rounded-full ${i < p.done_steps ? "bg-blue" : "bg-line"}`} />)}
      </div>
      <div className="mt-3 flex-1">
        {isBusy(p.open_job) ? <JobLine job={p.open_job!} /> : p.done_steps < p.total_steps && <p><span className="font-medium">{name}</span>{p.current_note && <span className="text-soft">: {p.current_note}</span>}</p>}
      </div>
    </li>
  );
}

function NewProject() {
  const go = useNavigate();
  const make = useMutation({ mutationFn: (body: object) => api.post<Project>("/projects", body), onSuccess: (p) => go(`/projects/${p.id}/drawings`) });
  return (
    <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); const f = new FormData(e.currentTarget); make.mutate({ name: f.get("name"), type: f.get("type") || null }); }}>
      <Problem error={make.error} />
      <Field label="Project name" name="name" required maxLength={160} autoFocus />
      <Select label="Building type" name="type" options={[{ value: "", label: "Not decided" }, ...TYPES.map((t) => ({ value: t, label: t }))]} />
      <Button type="submit" tone="main" busy={make.isPending}>Create project</Button>
    </form>
  );
}
