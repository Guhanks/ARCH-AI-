import { Maximize, Minus, Plus } from "lucide-react";
import { createContext, type ReactNode, useContext, useEffect, useLayoutEffect, useRef, useState } from "react";
import type { Point } from "../api/types";
import type { Box } from "../lib/plan";

/** World units per screen pixel, so marks and text keep their size while zooming. */
const Px = createContext(1);
export const usePx = () => useContext(Px);

interface View { x: number; y: number; w: number }

/** A drawing sheet with pan and zoom. Children draw in world units with Y pointing up. */
export function PlanCanvas({ box, onPoint, onMove, cursor = "grab", label, children, className = "h-[620px]", tools }: {
  box: Box; onPoint?: (p: Point) => void; onMove?: (p: Point) => void; cursor?: string; label: string; children: ReactNode; className?: string; tools?: ReactNode;
}) {
  const frame = useRef<HTMLDivElement>(null);
  const svg = useRef<SVGSVGElement>(null);
  const [size, setSize] = useState({ w: 800, h: 600 });
  const [view, setView] = useState<View | null>(null);
  const press = useRef<{ x: number; y: number; view: View; moved: boolean } | null>(null);

  useLayoutEffect(() => {
    const watch = new ResizeObserver(([e]) => setSize({ w: Math.max(50, e.contentRect.width), h: Math.max(50, e.contentRect.height) }));
    watch.observe(frame.current!);
    return () => watch.disconnect();
  }, []);

  const [x0, y0, x1, y1] = box;
  const fit = (): View => ({ x: (x0 + x1) / 2, y: (y0 + y1) / 2, w: Math.max((x1 - x0) * 1.14, ((y1 - y0) * 1.18 * size.w) / size.h, 1e-6) });
  const boxKey = box.map((v) => v.toFixed(2)).join();
  useEffect(() => setView(null), [boxKey]);
  const v = view ?? fit();
  const h = (v.w * size.h) / size.w;
  const px = v.w / size.w;

  const at = (e: { clientX: number; clientY: number }): Point => {
    const r = svg.current!.getBoundingClientRect();
    return [v.x - v.w / 2 + (e.clientX - r.left) * px, v.y + h / 2 - (e.clientY - r.top) * px];
  };
  const zoom = (factor: number, about: Point = [v.x, v.y]) => {
    const full = fit().w;
    const w = Math.min(full * 4, Math.max(full / 400, v.w * factor));
    const k = w / v.w;
    setView({ x: about[0] + (v.x - about[0]) * k, y: about[1] + (v.y - about[1]) * k, w });
  };
  const wheel = useRef(zoom);
  wheel.current = zoom;
  const point = useRef(at);
  point.current = at;
  useEffect(() => {
    // React listens passively, which would let the page scroll while zooming.
    const el = svg.current!;
    const on = (e: WheelEvent) => {
      e.preventDefault();
      wheel.current(Math.exp(Math.max(-60, Math.min(60, e.deltaY)) * 0.004), point.current(e));
    };
    el.addEventListener("wheel", on, { passive: false });
    return () => el.removeEventListener("wheel", on);
  }, []);

  return (
    <div ref={frame} className={`sheet-grid relative overflow-hidden rounded-md border border-line ${className}`}>
      <svg
        ref={svg} role="application" aria-label={label} tabIndex={0} className="absolute inset-0 size-full touch-none"
        viewBox={`${v.x - v.w / 2} ${-v.y - h / 2} ${v.w} ${h}`} style={{ cursor }}
        onPointerDown={(e) => {
          if (e.button > 1) return;
          press.current = { x: e.clientX, y: e.clientY, view: v, moved: false };
        }}
        onPointerMove={(e) => {
          const p = press.current;
          if (p && e.buttons) {
            const [dx, dy] = [e.clientX - p.x, e.clientY - p.y];
            if (!p.moved && Math.hypot(dx, dy) > 4) {
              p.moved = true;
              e.currentTarget.setPointerCapture(e.pointerId);
            }
            if (p.moved) setView({ ...p.view, x: p.view.x - dx * px, y: p.view.y + dy * px });
          } else onMove?.(at(e));
        }}
        onPointerUp={(e) => {
          // A shape that took the click has prevented the default. While panning, shapes get no events.
          if (press.current && !press.current.moved && !e.isDefaultPrevented()) onPoint?.(at(e));
          press.current = null;
        }}
        onKeyDown={(e) => {
          const step = v.w / 12;
          const go: Record<string, () => void> = {
            ArrowLeft: () => setView({ ...v, x: v.x - step }), ArrowRight: () => setView({ ...v, x: v.x + step }),
            ArrowUp: () => setView({ ...v, y: v.y + step }), ArrowDown: () => setView({ ...v, y: v.y - step }),
            "+": () => zoom(0.8), "=": () => zoom(0.8), "-": () => zoom(1.25), "0": () => setView(null),
          };
          if (go[e.key]) {
            e.preventDefault();
            go[e.key]();
          }
        }}
      >
        <Px value={px}><g transform="scale(1 -1)">{children}</g></Px>
      </svg>
      <div className="absolute right-2 bottom-2 flex overflow-hidden rounded border border-line bg-sheet">
        {([["Zoom out", Minus, () => zoom(1.35)], ["Zoom in", Plus, () => zoom(0.74)], ["Show everything", Maximize, () => setView(null)]] as const).map(([name, Icon, act]) => (
          <button key={name} type="button" title={name} aria-label={name} onClick={act} className="p-2 text-soft hover:bg-desk hover:text-ink"><Icon size={16} /></button>
        ))}
      </div>
      {tools && <div className="absolute top-2 left-2 flex max-w-[calc(100%-1rem)] flex-wrap gap-2">{tools}</div>}
    </div>
  );
}

/** Upright text at a world position. ``size`` is in screen pixels. */
export function Mark({ at, children, size = 12, color = "#15222e", dy = 0, bold }: { at: readonly number[]; children: ReactNode; size?: number; color?: string; dy?: number; bold?: boolean }) {
  const px = usePx();
  return (
    <text transform={`translate(${at[0]} ${at[1]}) scale(${px} ${-px})`} y={dy} fontSize={size} fill={color} textAnchor="middle" dominantBaseline="middle"
      fontWeight={bold ? 600 : 400} stroke="#fff" strokeWidth={3} strokeOpacity={0.85} paintOrder="stroke" className="pointer-events-none select-none">
      {children}
    </text>
  );
}
