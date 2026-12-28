import { FileUp } from "lucide-react";
import { useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import { api } from "../api/client";
import { useCanEdit, useDrawings, useJobs, useProjectId, useSend, useSystem } from "../api/hooks";
import type { Drawing, Job } from "../api/types";
import { Badge, Button, cx, Empty, Loading, Note, Problem, Screen } from "../components/ui";
import { size, when, word } from "../lib/words";

export function Drawings() {
  const id = useProjectId();
  const go = useNavigate();
  const edit = useCanEdit();
  const { data: system } = useSystem();
  const drawings = useDrawings();
  useJobs();
  const [over, setOver] = useState(false);
  const [failed, setFailed] = useState<{ name: string; error: unknown }[]>([]);
  const input = useRef<HTMLInputElement>(null);
  const upload = useSend(async (files: File[]) => {
    const bad: typeof failed = [];
    for (const file of files) {
      const form = new FormData();
      form.append("project_id", id);
      form.append("file", file);
      await api.post("/drawings/upload", form).catch((error) => bad.push({ name: file.name, error }));
    }
    setFailed(bad);
  });
  const list = drawings.data ?? [];
  const ready = list.some((d) => d.included && d.status === "NEEDS_REVIEW");
  const send = (files: FileList | null) => { if (files?.length) upload.mutate([...files]); if (input.current) input.current.value = ""; };

  return (
    <Screen title="Drawings" lead="Upload every floor of the building. Sections, elevations and window schedules help too." actions={ready && <Button tone="main" onClick={() => go("../review")}>Review drawings</Button>}>
      <div className="space-y-5">
        {edit && (
          <div
            onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
            onDrop={(e) => { e.preventDefault(); setOver(false); send(e.dataTransfer.files); }}
            className={cx("flex flex-wrap items-center justify-between gap-5 rounded-md border-2 border-dashed px-6 py-7", over ? "border-blue bg-blue-wash" : "border-line bg-sheet")}
          >
            <div className="flex items-center gap-4">
              <FileUp size={30} className="shrink-0 text-blue" aria-hidden />
              <div>
                <p className="text-lg font-semibold">Drop drawings here</p>
                <p className="text-soft">DXF gives the best result, then PDF exported from AutoCAD. PNG and JPG scans work but need more checking. Up to {system?.max_upload_mb ?? 100} MB each.</p>
              </div>
            </div>
            <input ref={input} type="file" multiple accept=".dxf,.pdf,.png,.jpg,.jpeg" className="sr-only" id="files" onChange={(e) => send(e.target.files)} tabIndex={-1} />
            <Button tone="main" busy={upload.isPending} onClick={() => input.current?.click()}>Choose files</Button>
          </div>
        )}
        {failed.map((f) => <Problem key={f.name} error={{ ...(f.error as object), message: `${f.name}: ${(f.error as Error).message}` }} />)}
        <Problem error={drawings.error} />
        {drawings.isPending && <Loading />}
        {drawings.data?.length === 0 && <Empty title="No drawings yet">DWG files have to be saved as DXF first: in AutoCAD, choose Save As and then DXF.</Empty>}
        {list.length > 0 && (
          <div className="overflow-x-auto rounded-md border border-line bg-sheet">
            <table className="w-full min-w-[720px] text-left">
              <thead className="border-b border-line text-sm text-soft"><tr>{["Drawing", "Contents", "Scale", "Uploaded", "State", ""].map((h) => <th key={h} className="px-4 py-2.5 font-medium">{h}</th>)}</tr></thead>
              <tbody className="divide-y divide-line">{list.map((d) => <Row key={d.id} d={d} edit={edit} />)}</tbody>
            </table>
          </div>
        )}
        {list.some((d) => d.file_type === "IMAGE") && <Note tone="warn" title="Scanned drawings need a careful review">Lines are traced from pixels, so check every wall, door and window in the geometry review.</Note>}
      </div>
    </Screen>
  );
}

function Row({ d, edit }: { d: Drawing; edit: boolean }) {
  const include = useSend((included: boolean) => api.patch(`/drawings/${d.id}`, { included }));
  const read = useSend(() => api.post<Job>(`/drawings/${d.id}/analyse`));
  return (
    <tr className={cx(!d.included && "text-soft")}>
      <td className="px-4 py-3">
        {d.status === "NEEDS_REVIEW" || d.status === "CONFIRMED" ? <Link to={`../review?d=${d.id}`} className="font-medium text-blue hover:underline">{d.title}</Link> : <span className="font-medium">{d.title}</span>}
        <span className="block text-sm text-soft">{d.file_type === "IMAGE" ? "Scan" : d.file_type}, {size(d.size)}</span>
        {d.error && <span className="block text-sm text-bad">{d.error}</span>}
      </td>
      <td className="px-4 py-3">{d.drawing_type ? word(d.drawing_type) : "–"}</td>
      <td className="px-4 py-3">{d.scale_status ? <>{word(d.scale_status)}{d.units && <span className="block text-sm text-soft">{d.units}</span>}</> : "–"}</td>
      <td className="px-4 py-3 text-sm">{when(d.created_at)}</td>
      <td className="px-4 py-3">{d.included ? <Badge state={d.status} /> : <Badge state={null}>Left out</Badge>}</td>
      <td className="px-4 py-3 text-right whitespace-nowrap">
        {edit && d.status === "FAILED" && d.included && <Button small tone="quiet" busy={read.isPending} onClick={() => read.mutate(undefined)}>Read again</Button>}
        {edit && <Button small tone="quiet" busy={include.isPending} onClick={() => include.mutate(!d.included)}>{d.included ? "Leave out" : "Use again"}</Button>}
      </td>
    </tr>
  );
}
