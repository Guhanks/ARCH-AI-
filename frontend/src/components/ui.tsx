import { AlertTriangle, Check, CircleAlert, Info, Loader2, X } from "lucide-react";
import { type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, useEffect, useId, useRef } from "react";
import { ApiError } from "../api/client";
import type { Issue } from "../api/types";
import { word } from "../lib/words";

const cx = (...parts: (string | false | null | undefined)[]) => parts.filter(Boolean).join(" ");

type Tone = "main" | "plain" | "quiet" | "danger";
const TONES: Record<Tone, string> = {
  main: "bg-blue text-white hover:bg-blue-dark disabled:bg-soft/50",
  plain: "border border-line bg-sheet text-ink hover:border-blue hover:text-blue disabled:text-soft disabled:hover:border-line",
  quiet: "text-blue hover:bg-blue-wash disabled:text-soft",
  danger: "border border-bad/40 bg-sheet text-bad hover:bg-bad-wash disabled:text-soft",
};

export function Button({
  tone = "plain", busy, small, children, className, disabled, ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { tone?: Tone; busy?: boolean; small?: boolean }) {
  return (
    <button
      type="button" {...rest} disabled={disabled || busy}
      className={cx("inline-flex items-center justify-center gap-2 rounded font-medium whitespace-nowrap transition-colors", small ? "min-h-8 px-2.5 text-sm" : "min-h-10 px-4", TONES[tone], className)}
    >
      {busy && <Loader2 size={16} className="animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

const FIELD = "w-full rounded border border-line bg-sheet px-2.5 min-h-10 hover:border-soft disabled:bg-desk disabled:text-soft";

export function Field({ label, hint, error, unit, className, ...rest }: InputHTMLAttributes<HTMLInputElement> & { label: string; hint?: ReactNode; error?: string; unit?: string }) {
  const id = useId();
  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1 block text-sm font-medium">{label}</label>
      <div className="relative">
        <input id={id} {...rest} aria-invalid={!!error} aria-describedby={hint || error ? `${id}-h` : undefined}
          className={cx(FIELD, rest.type === "number" && "num", unit && "pr-9", error && "border-bad")} />
        {unit && <span className="pointer-events-none absolute inset-y-0 right-3 flex items-center text-sm text-soft">{unit}</span>}
      </div>
      {(error || hint) && <p id={`${id}-h`} className={cx("mt-1 text-sm", error ? "text-bad" : "text-soft")}>{error ?? hint}</p>}
    </div>
  );
}

export function Select({ label, hideLabel, hint, options, className, ...rest }: SelectHTMLAttributes<HTMLSelectElement> & { label: string; hideLabel?: boolean; hint?: string; options: { value: string; label: string }[] }) {
  const id = useId();
  return (
    <div className={className}>
      <label htmlFor={id} className={hideLabel ? "sr-only" : "mb-1 block text-sm font-medium"}>{label}</label>
      <select id={id} {...rest} className={cx(FIELD, hideLabel && "min-h-8 text-sm")}>
        {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
      {hint && <p className="mt-1 text-sm text-soft">{hint}</p>}
    </div>
  );
}

export function Tick({ label, note, ...rest }: InputHTMLAttributes<HTMLInputElement> & { label: ReactNode; note?: ReactNode }) {
  return (
    <label className={cx("flex items-start gap-2.5 py-1", rest.disabled ? "text-soft" : "cursor-pointer")}>
      <input type="checkbox" {...rest} className="mt-1 size-4 shrink-0 accent-blue" />
      <span>{label}{note && <span className="block text-sm text-soft">{note}</span>}</span>
    </label>
  );
}

const STATES: Record<string, string> = {
  APPROVED: "good", CONFIRMED: "good", VALIDATED: "good", SUCCEEDED: "good", ACCEPTED: "good", PASS: "good",
  NEEDS_REVIEW: "warn", DRAFT: "warn", WAITING_FOR_USER: "warn", READY: "warn", NEEDS_REVISION: "warn", INSUFFICIENT_INFORMATION: "warn",
  INSUFFICIENT: "warn", FAILED: "bad", REJECTED: "bad", REFUSED: "bad", FAIL: "bad", RUNNING: "blue", QUEUED: "blue", READING: "blue",
};
const WASH: Record<string, string> = {
  good: "bg-good-wash text-good", warn: "bg-warn-wash text-warn", bad: "bg-bad-wash text-bad", blue: "bg-blue-wash text-blue", none: "bg-desk text-soft",
};
export function Badge({ state, children }: { state: string | null | undefined; children?: ReactNode }) {
  return <span className={cx("inline-flex items-center rounded px-2 py-0.5 text-sm font-medium whitespace-nowrap", WASH[STATES[state ?? ""] ?? "none"])}>{children ?? word(state)}</span>;
}

export function Panel({ title, side, children, className }: { title?: ReactNode; side?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={cx("rounded-md border border-line bg-sheet", className)}>
      {title && (
        <header className="flex min-h-12 items-center justify-between gap-3 border-b border-line px-4 py-2">
          <h2 className="font-semibold">{title}</h2>
          {side}
        </header>
      )}
      <div className="p-4">{children}</div>
    </section>
  );
}

export function Screen({ title, lead, actions, children }: { title: string; lead?: ReactNode; actions?: ReactNode; children: ReactNode }) {
  return (
    <div className="mx-auto max-w-[1500px] px-4 py-6 sm:px-6">
      <header className="mb-5 flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
        <div className="max-w-3xl">
          <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
          {lead && <p className="mt-1 text-soft">{lead}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </header>
      {children}
    </div>
  );
}

const NOTE = {
  info: { icon: Info, box: "border-blue/30 bg-blue-wash", text: "text-blue" },
  warn: { icon: AlertTriangle, box: "border-warn/30 bg-warn-wash", text: "text-warn" },
  bad: { icon: CircleAlert, box: "border-bad/30 bg-bad-wash", text: "text-bad" },
  good: { icon: Check, box: "border-good/30 bg-good-wash", text: "text-good" },
};
export function Note({ tone = "info", title, children, action, className }: { tone?: keyof typeof NOTE; title?: ReactNode; children?: ReactNode; action?: ReactNode; className?: string }) {
  const { icon: Icon, box, text } = NOTE[tone];
  return (
    <div role={tone === "bad" ? "alert" : "note"} className={cx("flex items-start gap-3 rounded-md border px-3.5 py-3", box, className)}>
      <Icon size={18} className={cx("mt-0.5 shrink-0", text)} aria-hidden />
      <div className="min-w-0 flex-1">
        {title && <p className={cx("font-semibold", text)}>{title}</p>}
        {children}
      </div>
      {action}
    </div>
  );
}

/** An error from the server, with whatever it listed as missing. */
export function Problem({ error, className }: { error: unknown; className?: string }) {
  if (!error) return null;
  const e = error as ApiError;
  const list = Array.isArray(e.details) ? (e.details as { message?: string; title?: string; statement?: string; field?: string }[]) : [];
  return (
    <Note tone="bad" title={e.message} className={className}>
      {list.length > 0 && (
        <ul className="mt-1 list-disc pl-5">
          {list.slice(0, 8).map((d, i) => <li key={i}>{d.field ? `${d.field}: ` : ""}{d.message ?? d.title ?? d.statement}</li>)}
        </ul>
      )}
    </Note>
  );
}

export function Issues({ items, onPick, actions }: { items: Issue[]; onPick?: (i: Issue) => void; actions?: (i: Issue) => ReactNode }) {
  return (
    <ul className="divide-y divide-line">
      {items.map((i, n) => {
        const bad = i.severity === "ERROR" || i.severity === "CRITICAL";
        const Icon = i.resolved_by ? Check : bad ? CircleAlert : i.severity === "WARNING" ? AlertTriangle : Info;
        return (
          <li key={`${i.code}-${n}`} className="flex items-start gap-2.5 py-2.5">
            <Icon size={17} aria-hidden className={cx("mt-0.5 shrink-0", i.resolved_by ? "text-good" : bad ? "text-bad" : i.severity === "WARNING" ? "text-warn" : "text-blue")} />
            <div className="min-w-0 flex-1">
              {onPick && i.element_ids?.length ? (
                <button type="button" className="text-left hover:text-blue hover:underline" onClick={() => onPick(i)}>{i.message}</button>
              ) : i.message}
              {i.resolved_by && <span className="block text-sm text-soft">Accepted by {i.resolved_by}</span>}
            </div>
            {actions?.(i)}
          </li>
        );
      })}
    </ul>
  );
}

export function Empty({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="rounded-md border border-dashed border-line bg-sheet px-6 py-14 text-center">
      <p className="text-lg font-semibold">{title}</p>
      {children && <div className="mx-auto mt-1 max-w-md text-soft">{children}</div>}
      {action && <div className="mt-5 flex justify-center gap-2">{action}</div>}
    </div>
  );
}

export function Loading({ children = "Loading" }: { children?: ReactNode }) {
  return <p className="flex items-center gap-2 py-10 text-soft" role="status"><Loader2 size={18} className="animate-spin" aria-hidden />{children}</p>;
}

export function Bar({ value, label }: { value: number; label: string }) {
  return (
    <div role="progressbar" aria-label={label} aria-valuenow={value} aria-valuemin={0} aria-valuemax={100} className="h-1.5 overflow-hidden rounded-full bg-line">
      <div className="h-full rounded-full bg-blue transition-[width] duration-500" style={{ width: `${Math.max(3, value)}%` }} />
    </div>
  );
}

export function Dialog({ title, open, onClose, children, wide }: { title: string; open: boolean; onClose: () => void; children: ReactNode; wide?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (open && !d?.open) d?.showModal();
    if (!open && d?.open) d.close();
  }, [open]);
  return (
    <dialog ref={ref} onClose={onClose} onClick={(e) => e.target === ref.current && onClose()} aria-label={title}
      className={cx("m-auto w-[calc(100%-2rem)] rounded-md border border-line bg-sheet p-0 text-ink backdrop:bg-ink/50", wide ? "max-w-6xl" : "max-w-lg")}>
      {open && (
        <>
          <header className="flex items-center justify-between border-b border-line px-5 py-3">
            <h2 className="text-lg font-semibold">{title}</h2>
            <button type="button" onClick={onClose} aria-label="Close" className="rounded p-1.5 text-soft hover:bg-desk hover:text-ink"><X size={18} /></button>
          </header>
          <div className="p-5">{children}</div>
        </>
      )}
    </dialog>
  );
}

export function Facts({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-5 gap-y-1.5">
      {items.map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-soft">{k}</dt>
          <dd className="min-w-0 break-words">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

export { cx };
