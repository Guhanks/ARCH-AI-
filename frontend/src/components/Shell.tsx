import {
  Box, Check, Compass, FileDown, FileSearch, Image, LayoutGrid, Loader2, Lock, type LucideIcon, Menu, Palette, PencilRuler, Ruler, Settings, ShieldCheck, Sparkles, SquarePen, Upload,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router";
import { api, useSession } from "../api/client";
import { isBusy, useJobs, useProject, useSend, useSteps } from "../api/hooks";
import type { Job, Step } from "../api/types";
import { stage, workflow } from "../lib/words";
import { Bar, Button, cx, Problem } from "./ui";

/** Screens in the order of the work. ``step`` is the server's name for the matching step. */
const SCREENS: { to: string; name: string; icon: LucideIcon; step: string; group: string }[] = [
  { to: "drawings", name: "Drawings", icon: Upload, step: "drawings", group: "Source" },
  { to: "review", name: "Drawing review", icon: FileSearch, step: "review", group: "Source" },
  { to: "geometry", name: "Geometry", icon: PencilRuler, step: "geometry", group: "Building" },
  { to: "orientation", name: "Orientation", icon: Compass, step: "orientation", group: "Building" },
  { to: "heights", name: "Heights and site", icon: Ruler, step: "heights", group: "Building" },
  { to: "concepts", name: "Exterior concepts", icon: Sparkles, step: "concepts", group: "Design" },
  { to: "adaptability", name: "Fit check", icon: ShieldCheck, step: "adaptability", group: "Design" },
  { to: "model", name: "3D model", icon: Box, step: "model", group: "Design" },
  { to: "materials", name: "Materials", icon: Palette, step: "model", group: "Design" },
  { to: "changes", name: "Changes", icon: SquarePen, step: "model", group: "Design" },
  { to: "renders", name: "Renders", icon: Image, step: "renders", group: "Results" },
  { to: "export", name: "Export", icon: FileDown, step: "export", group: "Results" },
];

export function TopBar({ children }: { children?: React.ReactNode }) {
  const { user, leave } = useSession();
  return (
    <div className="flex h-14 items-center justify-between gap-4 border-b border-line bg-sheet px-4">
      <div className="flex min-w-0 items-center gap-3">
        {children}
        <Link to="/" className="flex items-center gap-2 font-semibold whitespace-nowrap"><img src="/icon.svg" alt="" className="size-6" />Exterior Architect</Link>
      </div>
      <div className="flex items-center gap-3 text-sm">
        <span className="hidden text-soft sm:inline">{user?.name}</span>
        <Button small tone="quiet" onClick={leave}>Log out</Button>
      </div>
    </div>
  );
}

/** Materials and changes are no steps of their own: they open once a model exists. */
function sign(step: Step | undefined, to: string): Step | undefined {
  if (to !== "materials" && to !== "changes") return step;
  return step && step.state !== "DONE" ? { ...step, state: "LOCKED" } : undefined;
}

function StepSign({ step }: { step?: Step }) {
  if (!step) return null;
  const s = step.state;
  if (s === "DONE") return <Check size={15} className="text-good" aria-label="done" />;
  if (s === "WORKING") return <Loader2 size={15} className="animate-spin text-blue" aria-label="working" />;
  if (s === "ATTENTION") return <span className="size-2.5 rounded-full bg-[#d98a00]" role="img" aria-label="needs you" />;
  if (s === "TODO") return <span className="size-2.5 rounded-full border-2 border-blue" role="img" aria-label="next" />;
  return <Lock size={13} className="text-soft/60" aria-label="not yet available" />;
}

export function Shell() {
  const { data: project, error } = useProject();
  const { data: steps } = useSteps();
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  useEffect(() => { setOpen(false); window.scrollTo(0, 0); }, [pathname]);
  if (error) return <><TopBar /><div className="mx-auto max-w-xl p-8"><Problem error={error} /><Link className="mt-4 inline-block text-blue underline" to="/">All projects</Link></div></>;
  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[248px_1fr]">
      <a href="#work" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:bg-sheet focus:p-3">Skip to content</a>
      <aside className={cx("fixed inset-y-0 left-0 z-30 flex w-[248px] flex-col border-r border-line bg-sheet lg:sticky lg:top-0 lg:h-screen", !open && "max-lg:hidden")}>
        <Link to="/" className="flex h-14 items-center gap-2.5 border-b border-line px-4 text-sm text-soft hover:text-blue"><LayoutGrid size={16} />All projects</Link>
        <p className="truncate px-4 pt-4 pb-1 text-lg font-semibold" title={project?.name}>{project?.name ?? "…"}</p>
        <nav aria-label="Project" className="flex-1 overflow-y-auto px-2 pb-4">
          {["Source", "Building", "Design", "Results"].map((group) => (
            <div key={group}>
              <p className="px-2 pt-3 pb-1 text-sm text-soft">{group}</p>
              {SCREENS.filter((s) => s.group === group).map(({ to, name, icon: Icon, step }) => (
                <NavLink key={to} to={to} className={({ isActive }) => cx("flex min-h-9 items-center gap-2.5 rounded px-2 hover:bg-desk", isActive && "bg-blue-wash font-medium text-blue-dark")}>
                  <Icon size={17} aria-hidden className="shrink-0" />
                  <span className="flex-1">{name}</span>
                  <StepSign step={sign(steps?.find((s) => s.key === step), to)} />
                </NavLink>
              ))}
            </div>
          ))}
          <NavLink to="settings" className={({ isActive }) => cx("mt-3 flex min-h-9 items-center gap-2.5 rounded border-t border-line px-2 hover:bg-desk", isActive && "bg-blue-wash font-medium text-blue-dark")}><Settings size={17} aria-hidden />Project settings</NavLink>
        </nav>
        <Work />
      </aside>
      {open && <button type="button" aria-label="Close menu" className="fixed inset-0 z-20 bg-ink/40 lg:hidden" onClick={() => setOpen(false)} />}
      <div className="min-w-0">
        <TopBar><button type="button" aria-label="Menu" className="rounded p-2 hover:bg-desk lg:hidden" onClick={() => setOpen(true)}><Menu size={18} /></button></TopBar>
        <main id="work"><Outlet /></main>
      </div>
    </div>
  );
}

/** What the server is doing for this project right now. */
function Work() {
  const { data } = useJobs();
  const busy = (data ?? []).filter(isBusy);
  if (!busy.length) return null;
  return (
    <div className="border-t border-line p-4" aria-live="polite">
      {busy.slice(0, 2).map((j) => <JobLine key={j.job_id} job={j} />)}
    </div>
  );
}

export function JobLine({ job }: { job: Job }) {
  const last = job.trace.at(-1) as { note?: string; share?: number } | undefined;
  return (
    <div className="py-1.5">
      <p className="mb-1 flex justify-between gap-2 text-sm">
        <span>{job.current_agent ? stage(job.current_agent) : job.status === "QUEUED" ? `${workflow(job.workflow)}: waiting to start` : workflow(job.workflow)}{last?.share != null && last.note ? ` (${last.note.replaceAll("_", " ")})` : ""}</span>
        <span className="num text-soft">{job.progress}%</span>
      </p>
      <Bar value={job.progress} label={workflow(job.workflow)} />
    </div>
  );
}

/** Progress or failure of the newest job of a screen, with a way to try again. */
export function JobState({ job, className }: { job?: Job; className?: string }) {
  const retry = useSend((id: string) => api.post<Job>(`/jobs/${id}/retry`));
  if (!job) return null;
  if (isBusy(job)) return <div className={cx("rounded-md border border-line bg-sheet px-4 py-2", className)}><JobLine job={job} />{job.can_retry && <Button small onClick={() => retry.mutate(job.job_id)}>No news for a while. Start again</Button>}</div>;
  if (job.status !== "FAILED") return null;
  return (
    <div role="alert" className={cx("rounded-md border border-bad/30 bg-bad-wash px-4 py-3", className)}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <p className="font-semibold text-bad">{workflow(job.workflow)} stopped</p>
          <p>{job.error}</p>
          {job.issues.length > 0 && <ul className="mt-1 list-disc pl-5">{job.issues.slice(0, 6).map((i, n) => <li key={n}>{i.message}</li>)}</ul>}
        </div>
        {job.can_retry && <Button small busy={retry.isPending} onClick={() => retry.mutate(job.job_id)}>Try again</Button>}
      </div>
      <Problem error={retry.error} className="mt-2" />
    </div>
  );
}

/** Sends people to the step that has to come first. */
export function Before({ title, to, action, children }: { title: string; to: string; action: string; children?: React.ReactNode }) {
  const go = useNavigate();
  return (
    <div className="rounded-md border border-dashed border-line bg-sheet px-6 py-14 text-center">
      <p className="text-lg font-semibold">{title}</p>
      <div className="mx-auto mt-1 max-w-md text-soft">{children}</div>
      <Button tone="main" className="mt-5" onClick={() => go(`../${to}`)}>{action}</Button>
    </div>
  );
}
