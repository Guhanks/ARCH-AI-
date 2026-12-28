"""Measure the pipeline on the benchmark plans and write a report (spec section 20.4).

    python -m scripts.evaluate_benchmarks [--out FOLDER] [--processes N]

The benchmark plans are drawn by this repository, so their true geometry is known
exactly. That makes the numbers precise, and also optimistic: they say nothing about
how an office's own drawings are read. Put those in ``tests/golden/real`` (see the
README there) and this script reports on them separately.

Exits with an error when a target is missed. The one target that has no tolerance is
the false-approval rate.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import sys
import time
from collections import defaultdict
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REAL = ROOT / "tests" / "golden" / "real"
FORMATS = ("GLB", "DAE", "IFC", "SKP")

#: metric -> (title, unit, target, True when higher is better)
METRICS = {
    "wall_precision": ("Walls found that are real", "%", 100.0, True),
    "wall_recall": ("Real walls that were found", "%", 100.0, True),
    "opening_recall": ("Doors and windows found, right type and size", "%", 100.0, True),
    "opening_precision": ("Doors and windows found that are real", "%", 100.0, True),
    "room_accuracy": ("Rooms with the right name and place", "%", 100.0, True),
    "dimension_accuracy": ("Written dimensions read correctly (DXF)", "%", 100.0, True),
    "scale_accuracy": ("Scale worked out correctly without help", "%", 100.0, True),
    "geometry_deviation_mm": ("Largest footprint error", "mm", 12.0, False),
    "orientation_accuracy": ("North arrow read within 0.5 degrees", "%", 100.0, True),
    "false_approval_rate": ("Broken designs and models approved", "%", 0.0, False),
    "false_rejection_rate": ("Good designs and models refused", "%", 0.0, False),
    "model_completeness": ("Expected parts present in the model file", "%", 100.0, True),
    "export_success": ("Exports that read back identical", "%", 100.0, True),
    "revision_preservation": ("Parts outside an edit left identical", "%", 100.0, True),
}

Tally = dict[str, list[float]]  # metric -> [hits, out of]; deviation -> [largest]


def recognition(name: str, kind: str) -> tuple[Tally, list[str]]:
    from shapely.affinity import translate
    from shapely.geometry import Point

    from drawing_engine.analysis import analyse
    from shared.plan_geometry import union_of, wall_line
    from tests.benchmarks.draw import true_footprint, true_walls
    from tests.benchmarks.shapes import by_name
    from tests.helpers import building, primitives

    limit = 0.004 if kind == "dxf" else 0.012
    truth, plan, prims = by_name(name), building(name, kind, heights=False), primitives(name, kind)
    t: dict[str, list[float]] = defaultdict(lambda: [0, 0])
    notes: list[str] = []

    def score(metric: str, ok: bool, what: str = "") -> None:
        t[metric][0] += ok
        t[metric][1] += 1
        if not ok:
            notes.append(f"{name}.{kind}: {METRICS[metric][0]}: {what}")

    want0, got0 = true_footprint(truth.floors[0]).bounds, union_of(plan.floors[0].footprint).bounds
    dx, dy = want0[0] - got0[0], want0[1] - got0[1]
    worst = 0.0
    found = {f.level_index: f for f in plan.floors}
    for floor in truth.floors:
        got = found.get(floor.index)
        walls, spaces = true_walls(floor), [*got.rooms, *got.voids] if got else []
        lines = {w.wall_id: (translate(wall_line(w), dx, dy), w.thickness) for w in got.walls} if got else {}
        used: set[str] = set()
        for line, thickness in walls:
            near = min(lines, key=lambda i: lines[i][0].hausdorff_distance(line), default=None)
            ok = (near is not None and near not in used and lines[near][0].hausdorff_distance(line) <= 0.13
                  and abs(lines[near][1] - thickness) <= limit)  # fmt: skip
            if ok:
                used.add(near)
            score("wall_recall", ok, f"wall near {line.centroid.x:.2f}, {line.centroid.y:.2f}")
        for i in lines:
            score("wall_precision", i in used, f"{i} is not in the drawing")
        openings = {o.opening_id: o for o in got.openings} if got else {}
        used = set()
        for op in floor.openings:
            hit = next((i for i, o in openings.items() if i not in used and o.opening_type.value[0] == op.kind
                        and math.dist((o.center[0] + dx, o.center[1] + dy), op.at) <= limit
                        and abs(o.width - op.width) <= 2 * limit), None)  # fmt: skip
            if hit:
                used.add(hit)
            score("opening_recall", hit is not None, f"{op.kind} at {op.at}")
        for i in openings:
            score("opening_precision", i in used, f"{i} is not in the drawing")
        for text, at in floor.labels:
            point = Point(at[0] - dx, at[1] - dy)
            ok = any(s.label == text and union_of([s.boundary]).contains(point) for s in spaces)
            score("room_accuracy", ok, text)
        if got:
            worst = max(worst, translate(union_of(got.footprint), dx, dy).hausdorff_distance(true_footprint(floor)))
    t["geometry_deviation_mm"] = [worst * 1000, 1]

    scale = analyse("DRW-1", prims).scale.metres_per_unit
    expected = 0.001 if kind == "dxf" else 100 * 0.0254 / 72  # drawn in mm; plotted at 1:100, 72 points to the inch
    score("scale_accuracy", scale is not None and abs(scale / expected - 1) < 0.002, f"{scale}")
    if kind == "dxf":
        sizes = []
        for floor in truth.floors:
            x0, y0, x1, y1 = true_footprint(floor).bounds
            sizes += [x1 - x0, y1 - y0, x1 - x0]
        for size, dim in zip(sizes, prims.dimensions, strict=False):
            ok = abs(dim.measured * 0.001 - size) < 0.002 and abs(float(dim.label or 0) * 0.001 - size) < 0.002
            score("dimension_accuracy", ok, f"{dim.label} instead of {size:.3f} m")
        score("dimension_accuracy", len(sizes) == len(prims.dimensions), "number of dimensions")
    north = plan.orientation.north_angle
    gap = 999 if north is None else abs((north - truth.north + 180) % 360 - 180)
    score("orientation_accuracy", gap <= 0.5, f"{north} instead of {truth.north}")
    return dict(t), notes


def concept_gate(name: str) -> tuple[Tally, list[str]]:
    """Every style must pass; every deliberately broken copy must not."""
    from adaptability_engine import check_concept
    from adaptability_engine.tests.test_mutations import MUTATIONS
    from ai_engine.agents.exterior_design.designer import design
    from shared.contracts import DesignPreferences
    from shared.enums import DesignStyle, GateOutcome
    from tests.helpers import building

    bad, good, notes = [0, 0], [0, 0], []
    for style in DesignStyle:
        u = building(name)
        good[1] += 1
        if check_concept(u, design(u, 1, "C-1", style, DesignPreferences()), 1).outcome is not GateOutcome.APPROVED:
            good[0] += 1
            notes.append(f"{name}: a good {style.value} design was refused")
    for mutate in MUTATIONS:
        u = building(name)
        c = design(u, 1, "C-1", DesignStyle.CONTEMPORARY, DesignPreferences())
        mutate(u, c)
        bad[1] += 1
        if check_concept(u, c, 1).outcome is GateOutcome.APPROVED:
            bad[0] += 1
            notes.append(f"{name}: APPROVED A BROKEN DESIGN ({mutate.__name__})")
    return {"false_approval_rate": bad, "false_rejection_rate": good}, notes


def model_gate(name: str) -> tuple[Tally, list[str]]:
    from geometry_engine.interchange.glb import write_glb
    from geometry_engine.kernel import build_model
    from shared.enums import GateOutcome
    from tests.compliance.test_model_gate import EDITS, SABOTAGE, edit_plan, gate, rebuild
    from tests.helpers import approved_concept, building

    u = building(name)
    c = approved_concept(u)
    bad, notes = [0, 0], []
    for case, damage in SABOTAGE.items():
        model = build_model(u, c, "M-1")
        damage(model)
        bad[1] += 1
        if gate(u, c, rebuild(model)).outcome is GateOutcome.APPROVED:
            bad[0] += 1
            notes.append(f"{name}: APPROVED A BROKEN MODEL ({case})")
    for how in EDITS:  # consistent with itself, but built from a plan nobody approved
        altered = building(name)
        edit_plan(altered, how)
        bad[1] += 1
        data = write_glb(build_model(altered, approved_concept(altered), "M-1"))
        if gate(u, c, data).outcome is GateOutcome.APPROVED:
            bad[0] += 1
            notes.append(f"{name}: APPROVED A MODEL OF ANOTHER PLAN ({how})")
    return {"false_approval_rate": bad}, notes


def models(name: str, style: str) -> tuple[Tally, list[str]]:
    """Build, check, count the parts in the file, and reopen all four exports."""
    from export_engine.asset_validator import read_glb, reference_boxes, verify
    from geometry_engine.interchange.dae import write_dae
    from geometry_engine.interchange.glb import write_glb
    from geometry_engine.interchange.ifc import write_ifc
    from geometry_engine.kernel import build_model
    from geometry_engine.sketchup.writer import write_skp
    from tests.helpers import approved_concept, building
    from validation_engine.validate import validate_model

    u = building(name)
    c = approved_concept(u, style)
    model = build_model(u, c, "M-1")
    glb = write_glb(model)
    notes = []
    refused = not validate_model(glb, u, c, model.manifest).passed
    if refused:
        notes.append(f"{name}: a good {style} model was refused")
    # What must be there, worked out from the plan and the design, not from the model.
    expected = {f"WALL-{w}" for w in u.walls()} | {f"SLAB-{f.floor_id}" for f in u.floors}
    # A doorway in a wall shared by two split levels is on both plans but is one door.
    expected |= {f"{o.opening_type.value}-{o.same_as or i}" for i, o in u.openings().items()}
    expected |= {r.roof_id for r in c.roofs} | {k.component_id for k in c.components} | {e.element_id for e in c.elements}
    there = read_glb(glb).keys()
    missing = {i for i in expected if i not in there and not any(p.startswith(f"{i}-") for p in there)}
    notes += [f"{name} {style}: {i} is missing from the model" for i in sorted(missing)]
    data = {"GLB": lambda: glb, "DAE": lambda: write_dae(model)[0], "IFC": lambda: write_ifc(model, u),
            "SKP": lambda: write_skp(model)}  # fmt: skip
    reference, good = reference_boxes(glb), 0
    for fmt in FORMATS:
        result = verify(fmt, data[fmt](), model.manifest, reference)
        good += result.ok
        if not result.ok:
            notes.append(f"{name} {style} {fmt}: {result.summary}")
    return {
        "false_rejection_rate": [int(refused), 1],
        "model_completeness": [len(expected) - len(missing), len(expected)],
        "export_success": [good, len(FORMATS)],
    }, notes


def revision(index: int) -> tuple[Tally, list[str]]:
    """Of the parts an edit did not name, how many are identical afterwards?"""
    from tests.revision.test_revisions import CASES, revise

    name, style, text, _ = CASES[index]
    impact = revise(name, style, text)[-1]
    outside = impact.unchanged_count + len(impact.unexpected)
    notes = [f"{name}: '{text}' also changed {', '.join(impact.unexpected[:5])}"] if impact.unexpected else []
    return {"revision_preservation": [impact.unchanged_count, outside]}, notes


def real_drawing(path: str) -> dict:
    """Read one of the office's drawings and compare it with the counts someone checked by hand."""
    from collections import Counter

    from drawing_engine.analysis import analyse
    from drawing_engine.ingestion import read_dxf, read_pdf
    from drawing_engine.reconstruction.building import reconstruct
    from drawing_engine.reconstruction.scale import from_user
    from shared.contracts.drawing import DrawingConfirmation
    from shared.plan_geometry import union_of

    source = Path(path)
    record = source.with_suffix(".json")
    truth = json.loads(record.read_text("utf-8")) if record.exists() else {}
    out: dict = {"file": source.name, "checked_by_hand": bool(truth.get("floors")), "floors": [], "problems": []}
    try:
        data = source.read_bytes()
        prims = read_dxf(data) if source.suffix.lower() == ".dxf" else read_pdf(data)
        given = DrawingConfirmation.model_validate(truth.get("confirm", {}))
        analysis = analyse("DRW-1", prims, given.layer_roles)
        out["scale"] = analysis.scale.metres_per_unit
        out["questions"] = [i.message for i in analysis.issues]
        chosen = given.metres_per_unit or analysis.scale.metres_per_unit
        if chosen is None:
            raise ValueError("The scale is not known. Add confirm.metres_per_unit to the record.")
        analysis.scale = from_user(chosen)
        by_id = {v.view_id: v for v in given.views}
        for view in analysis.views:
            if view.view_id in by_id:
                view.drawing_type = by_id[view.view_id].drawing_type
                view.floor_index = by_id[view.view_id].floor_index
        align = {v.view_id: v.align_from for v in given.views if v.align_from}
        plan = reconstruct("PRJ-1", source.stem, analysis, prims, given.layer_roles, align)
    except Exception as exc:  # a real drawing that cannot be read is a result, not a crash
        out["problems"].append(f"{type(exc).__name__}: {exc}")
        return out
    for floor in plan.floors:
        kinds = Counter(o.opening_type.value for o in floor.openings)
        out["floors"].append({
            "index": floor.level_index, "footprint_area": round(union_of(floor.footprint).area, 2),
            "walls": len(floor.walls), "doors": kinds["DOOR"], "windows": kinds["WINDOW"],
            "ventilators": kinds["VENTILATOR"],
            "rooms": sorted(r.label for r in floor.rooms if r.label),
        })  # fmt: skip
    seen = {f["index"]: f for f in out["floors"]}
    for want in truth.get("floors", []):
        got = seen.get(want["index"])
        if got is None:
            out["problems"].append(f"Floor {want['index']} was not found.")
            continue
        for key in ("walls", "doors", "windows", "ventilators"):
            if key in want and want[key] != got[key]:
                out["problems"].append(f"Floor {want['index']}: {got[key]} {key} found, {want[key]} expected.")
        if "footprint_area" in want and abs(got["footprint_area"] / want["footprint_area"] - 1) > 0.01:
            out["problems"].append(
                f"Floor {want['index']}: {got['footprint_area']} m2 found, {want['footprint_area']} m2 expected.")
        missing = sorted(set(want.get("rooms", [])) - set(got["rooms"]))
        if missing:
            out["problems"].append(f"Floor {want['index']}: rooms not found: {', '.join(missing)}.")
    return out


def _timed(fn: Callable, args: tuple):
    start = time.perf_counter()
    return fn(*args), time.perf_counter() - start


def run(processes: int) -> dict:
    from shared.enums import DesignStyle
    from tests.benchmarks.shapes import ALL
    from tests.revision.test_revisions import CASES

    names = [f().name for f in ALL]
    jobs: list[tuple[Callable, tuple]] = [(model_gate, (n,)) for n in ("l_shaped", "courtyard", "cantilever", "irregular")]
    jobs += [(models, (n, s.value)) for n in names for s in DesignStyle]
    jobs += [(concept_gate, (n,)) for n in names]
    jobs += [(revision, (i,)) for i in range(len(CASES))]
    jobs += [(recognition, (n, k)) for n in names for k in ("dxf", "pdf")]
    drawings = sorted(p for p in REAL.glob("*") if p.suffix.lower() in (".dxf", ".pdf"))
    totals: Tally = {m: [0, 0] for m in METRICS}
    notes: list[str] = []
    start = time.perf_counter()
    with ProcessPoolExecutor(processes) as pool:
        waiting = [pool.submit(_timed, fn, args) for fn, args in jobs]
        real = [pool.submit(real_drawing, str(p)) for p in drawings]
        for done in waiting:
            (tally, said), _ = done.result()
            notes += said
            for metric, (hits, out_of) in tally.items():
                if metric == "geometry_deviation_mm":
                    totals[metric] = [max(totals[metric][0], hits), totals[metric][1] + 1]
                else:
                    totals[metric] = [totals[metric][0] + hits, totals[metric][1] + out_of]
        real_results = [r.result() for r in real]
    metrics = {}
    for metric, (hits, out_of) in totals.items():
        title, unit, target, higher = METRICS[metric]
        value = round(hits, 2) if unit == "mm" else round(100 * hits / out_of, 3)
        metrics[metric] = {
            "title": title, "value": value, "unit": unit, "target": target, "samples": int(out_of),
            "met": value >= target if higher else value <= target,
        }  # fmt: skip
    return {
        "made": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "python": platform.python_version(),
        "seconds": round(time.perf_counter() - start, 1),
        "benchmark_plans": len(names),
        "metrics": metrics,
        "misses": notes,
        "real_drawings": real_results,
    }


def as_markdown(report: dict) -> str:
    rows = "\n".join(
        f"| {m['title']} | {m['value']:g} {m['unit']} | {m['target']:g} {m['unit']} | {m['samples']} | "
        f"{'yes' if m['met'] else '**no**'} |"
        for m in report["metrics"].values()
    )
    misses = "\n".join(f"- {n}" for n in report["misses"]) or "None."
    if report["real_drawings"]:
        real = "\n".join(
            f"- **{r['file']}** ({'compared with a hand check' if r['checked_by_hand'] else 'no hand check to compare with'}): "
            + ("; ".join(r["problems"]) or "no difference found")
            + "".join(f"\n  - floor {f['index']}: {f['walls']} walls, {f['doors']} doors, {f['windows']} windows, "
                      f"{f['footprint_area']} m2" for f in r["floors"])
            for r in report["real_drawings"]
        )  # fmt: skip
    else:
        real = "None yet. `tests/golden/real/README.md` says how to add them."
    return f"""# Benchmark results

Made by `python -m scripts.evaluate_benchmarks` on {report['made']} (Python {report['python']}, {report['seconds']} s).

These {report['benchmark_plans']} plans are drawn by this repository, each as DXF and as PDF, so the right answers are
known exactly. Real office drawings are messier. **These numbers do not predict accuracy on real drawings.**

| What | Result | Target | Samples | Met |
|---|---|---|---|---|
{rows}

## Misses

{misses}

## Real drawings

{real}
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "artifacts" / "benchmark")
    parser.add_argument("--processes", type=int, default=max(1, min(8, (os.cpu_count() or 2) - 1)))
    args = parser.parse_args()
    report = run(args.processes)
    text = as_markdown(report)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "benchmark-results.json").write_text(json.dumps(report, indent=2), "utf-8", newline="\n")
    (args.out / "benchmark-results.md").write_text(text, "utf-8", newline="\n")
    sys.stdout.reconfigure(encoding="utf-8")
    print(text)
    print(f"Written to {args.out}")
    return 0 if all(m["met"] for m in report["metrics"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
