import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useParams } from "react-router";
import { api } from "./client";
import type {
  Building, BuildingDetail, Concept, ConceptDetail, Drawing, Export, Job, Model, ModelDetail, Project, Render, Revision, Step, System,
} from "./types";

/** Every query of a project starts with the same key, so one call refreshes all of it. */
const key = (project: string, ...rest: string[]) => ["project", project, ...rest];

export function useProjectId(): string {
  return useParams().projectId!;
}

function useList<T>(name: string) {
  const id = useProjectId();
  return useQuery({ queryKey: key(id, name), queryFn: () => api.get<T[]>(`/projects/${id}/${name}`) });
}

/** One item, fetched by its own address but refreshed together with its project. */
export function useItem<T>(path: string | null | undefined) {
  const id = useProjectId();
  return useQuery({ queryKey: key(id, "item", path ?? ""), queryFn: () => api.get<T>(path!), enabled: !!path });
}

export const useSystem = () => useQuery({ queryKey: ["system"], queryFn: () => api.get<System>("/system"), staleTime: 600_000 });
export const useProject = () => useItem<Project>(`/projects/${useProjectId()}`);
export const useSteps = () => useList<Step>("steps");
export const useDrawings = () => useList<Drawing>("drawings");
export const useBuildings = () => useList<Building>("buildings");
export const useConcepts = () => useList<Concept>("concepts");
export const useModels = () => useList<Model>("models");
export const useRenders = () => useList<Render>("renders");
export const useExports = () => useList<Export>("exports");
export const useRevisions = () => useList<Revision>("revisions");
export const useBuilding = (id?: string | null) => useItem<BuildingDetail>(id && `/buildings/${id}`);
export const useConcept = (id?: string | null) => useItem<ConceptDetail>(id && `/concepts/${id}`);
export const useModel = (id?: string | null) => useItem<ModelDetail>(id && `/models/${id}`);

export function useCanEdit(): boolean {
  const { data } = useProject();
  return data ? data.role !== "VIEWER" : false;
}

const BUSY = ["QUEUED", "RUNNING"];

/** Watches the jobs of a project and refreshes everything when one moves on. */
export function useJobs() {
  const id = useProjectId();
  const client = useQueryClient();
  const jobs = useQuery({
    queryKey: ["jobs", id],
    queryFn: () => api.get<Job[]>(`/projects/${id}/jobs`),
    refetchInterval: (q) => (q.state.data?.some((j) => BUSY.includes(j.status)) ? 1000 : 8000),
  });
  const seen = useRef("");
  const now = (jobs.data ?? []).map((j) => `${j.job_id}:${j.status}:${j.completed_stages.length}`).join();
  useEffect(() => {
    if (seen.current && now && seen.current !== now) void client.invalidateQueries({ queryKey: ["project", id] });
    if (now) seen.current = now;
  }, [now, id, client]);
  return jobs;
}

/** The newest job of one kind, for "is it still working?" on a screen. */
export function useJobOf(workflow: string): Job | undefined {
  return useJobs().data?.find((j) => j.workflow === workflow);
}
export const isBusy = (j?: Job | null) => !!j && BUSY.includes(j.status);

/** Send something, then refresh the project and its jobs. */
export function useSend<In, Out>(send: (input: In) => Promise<Out>, done?: (out: Out, input: In) => void) {
  const id = useParams().projectId;
  const client = useQueryClient();
  return useMutation({
    mutationFn: send,
    onSuccess: async (out, input) => {
      await Promise.all([
        client.invalidateQueries({ queryKey: ["project", id] }),
        client.invalidateQueries({ queryKey: ["jobs", id] }),
        client.invalidateQueries({ queryKey: ["projects"] }),
      ]);
      done?.(out, input);
    },
  });
}

/** Images and models need the login token, so they are fetched and shown from memory. */
export function useBlob(path: string | null | undefined) {
  return useQuery({ queryKey: ["blob", path], queryFn: () => api.blob(path!), enabled: !!path, staleTime: Infinity, gcTime: 300_000 });
}

export function useBlobUrl(path: string | null | undefined): string | undefined {
  const { data } = useBlob(path);
  const [url, setUrl] = useState<string>();
  useEffect(() => {
    if (!data) return setUrl(undefined);
    const made = URL.createObjectURL(data);
    setUrl(made);
    return () => URL.revokeObjectURL(made);
  }, [data]);
  return url;
}
