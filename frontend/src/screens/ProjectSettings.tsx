import { useNavigate } from "react-router";
import { api, useSession } from "../api/client";
import { useItem, useProject, useProjectId, useSend, useSystem } from "../api/hooks";
import type { Activity, Member, Project } from "../api/types";
import { Button, Field, Loading, Note, Panel, Problem, Screen, Select, Tick } from "../components/ui";
import { when } from "../lib/words";

const ROLES = [{ value: "VIEWER", label: "Viewer: can look" }, { value: "EDITOR", label: "Editor: can work" }, { value: "OWNER", label: "Owner: can also manage" }];
const DONE: Record<string, string> = {
  "project.created": "created the project", "project.updated": "changed the project settings", "file.uploaded": "uploaded a drawing", "drawing.confirmed": "reviewed a drawing", "drawing.updated": "changed a drawing entry",
  "building.created": "made a building version", "building.edited": "corrected the geometry", "building.heights": "entered heights", "building.site": "changed the site", "building.orientation": "set the orientation",
  "building.approved": "approved the building", "concept.created": "generated a design", "concept.approved": "approved a design", "concept.rejected": "rejected a design", "model.built": "built a 3D model", "model.validated": "validated a model again",
  "render.requested": "started a render", "revision.requested": "asked for a change", "export.approved": "released a model", "export.created": "packed an export", "export.downloaded": "downloaded an export", "member.set": "set a member's role", "member.removed": "removed a member",
};

export function ProjectSettings() {
  const id = useProjectId();
  const go = useNavigate();
  const { data: project } = useProject();
  const { data: system } = useSystem();
  const members = useItem<Member[]>(`/projects/${id}/members`);
  const activity = useItem<Activity[]>(`/projects/${id}/activity?limit=100`);
  const me = useSession((s) => s.user);
  const patch = useSend((body: object) => api.patch<Project>(`/projects/${id}`, body), (p) => p.status === "ARCHIVED" && go("/"));
  const set = useSend((m: object) => api.put<Member[]>(`/projects/${id}/members`, m));
  const remove = useSend((user: string) => api.delete<Member[]>(`/projects/${id}/members/${user}`));
  if (!project) return <Screen title="Project settings"><Loading /></Screen>;
  const owner = project.role === "OWNER";
  return (
    <Screen title="Project settings">
      <div className="grid items-start gap-4 xl:grid-cols-2">
        <div className="space-y-4">
          <Panel title="Project">
            <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); const f = new FormData(e.currentTarget); patch.mutate({ name: f.get("name"), type: f.get("type") || null }); }}>
              <fieldset disabled={!owner} className="space-y-3"><Field label="Name" name="name" defaultValue={project.name} required maxLength={160} /><Field label="Type" name="type" defaultValue={project.type ?? ""} maxLength={60} /></fieldset>
              <Problem error={patch.error} />
              {owner && <div className="flex justify-between gap-2"><Button type="submit" tone="main" busy={patch.isPending}>Save</Button><Button onClick={() => patch.mutate({ status: project.status === "ACTIVE" ? "ARCHIVED" : "ACTIVE" })}>{project.status === "ACTIVE" ? "Archive project" : "Make active again"}</Button></div>}
            </form>
          </Panel>
          <Panel title="AI service">
            <Tick label="Use Google Gemini for this project" disabled={!owner || !system?.ai_available} checked={project.allow_ai} onChange={(e) => patch.mutate({ allow_ai: e.target.checked })}
              note="Sends layer names, the outline facts of the building, your design notes and the words of your change requests. Never the drawing files, project name or people." />
            {system && !system.ai_available && <Note className="mt-3">No Gemini key is set on this server, so the rule-based designer does all the work.</Note>}
          </Panel>
          <Panel title="People">
            <Problem error={members.error ?? set.error ?? remove.error} className="mb-3" />
            <ul className="divide-y divide-line">
              {members.data?.map((m) => (
                <li key={m.user_id} className="flex flex-wrap items-center justify-between gap-3 py-2.5">
                  <span><span className="block font-medium">{m.name}{m.user_id === me?.id && " (you)"}</span><span className="text-sm text-soft">{m.email}</span></span>
                  <span className="flex items-center gap-2"><Select hideLabel label={`Role of ${m.name}`} value={m.role} disabled={!owner} onChange={(e) => set.mutate({ email: m.email, role: e.target.value })} options={ROLES} />{owner && <Button small tone="quiet" onClick={() => remove.mutate(m.user_id)}>Remove</Button>}</span>
                </li>
              ))}
            </ul>
            {owner && <form className="mt-3 flex flex-wrap items-end gap-2 border-t border-line pt-3" onSubmit={(e) => { e.preventDefault(); const form = e.currentTarget; const f = new FormData(form); set.mutate({ email: f.get("email"), role: f.get("role") }, { onSuccess: () => form.reset() }); }}>
              <Field label="Add by email address" name="email" type="email" required className="min-w-56 flex-1" /><Select label="Role" name="role" options={ROLES} defaultValue="EDITOR" /><Button type="submit" busy={set.isPending}>Add</Button>
            </form>}
          </Panel>
        </div>
        <Panel title="History">
          <Problem error={activity.error} />
          <ol className="divide-y divide-line">{activity.data?.map((a) => <li key={a.id} className="flex justify-between gap-4 py-2"><span><span className="font-medium">{a.user ?? "System"}</span> {DONE[a.action] ?? a.action}</span><span className="text-sm whitespace-nowrap text-soft">{when(a.timestamp)}</span></li>)}</ol>
        </Panel>
      </div>
    </Screen>
  );
}
