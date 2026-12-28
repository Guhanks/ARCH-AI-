"""Mandatory check 2: external walls and facade elements belong together."""

from __future__ import annotations

from shapely.geometry import LineString

from adaptability_engine.context import Context
from adaptability_engine.rules import elements
from adaptability_engine.rules.base import fail, insufficient, result
from shared.contracts.validation import CheckResult, Finding
from shared.enums import FACADE_ADDITIONS, WallType
from shared.enums import ComponentType as C

ABOVE_FLOOR = 1.5  # an element may rise this far above its floor, as a parapet does


def check_concept(ctx: Context) -> CheckResult:
    if not ctx.uabm.facades:
        return insufficient("FACADE_MAPPING", "FACADES_UNKNOWN", "No facades were found on the plan.")
    out: list[Finding] = []
    facades = {f.facade_id: f for f in ctx.uabm.facades}
    materials = {m.material_id for m in ctx.concept.materials}
    treated: set[str] = set()
    for t in ctx.concept.facade_treatments:
        f = facades.get(t.facade_id)
        if f is None:
            out.append(fail("FACADE_UNKNOWN", f"{t.facade_id} is not on this building.", [t.facade_id]))
            continue
        if set(t.wall_ids) != set(f.wall_ids):
            out.append(fail("FACADE_WALLS_CHANGED", f"{t.facade_id} is linked to the wrong walls.", [t.facade_id],
                            sorted(f.wall_ids), sorted(t.wall_ids)))  # fmt: skip
        if t.material_id not in materials:
            out.append(fail("MATERIAL_UNKNOWN", f"{t.facade_id} uses a material that is not defined.", [t.facade_id]))
        treated |= set(t.wall_ids)
    for floor_id, material in ctx.concept.floor_finishes.items():
        if material not in materials:
            out.append(fail("MATERIAL_UNKNOWN", f"{floor_id} uses a material that is not defined.", [floor_id]))
    outer = [w for f in ctx.uabm.floors for w in f.walls if w.wall_type is WallType.EXTERNAL]
    hosted = {w for f in facades.values() for w in f.wall_ids}
    for w in outer:
        if w.wall_id in hosted and w.wall_id not in treated:
            out.append(fail("WALL_UNTREATED", f"{w.wall_id} has no facade treatment.", [w.wall_id]))
    slab = ctx.uabm.vertical.slab_thickness.value if ctx.uabm.vertical.slab_thickness.usable else 0.0
    for k in ctx.concept.components:
        f = facades.get(k.facade_id)
        if f is None:
            out.append(fail("FACADE_UNKNOWN", f"{k.component_id} is attached to a facade that does not exist.",
                            [k.component_id]))  # fmt: skip
            continue
        if k.u_start < -ctx.tol.boundary or k.u_end > f.length + ctx.tol.boundary:
            out.append(fail("ELEMENT_BEYOND_FACADE", f"{k.component_id} runs past the end of its wall.",
                            [k.component_id, f.facade_id], [0, f.length], [k.u_start, k.u_end]))  # fmt: skip
        if f.floor_id in ctx.spans:
            base, top = ctx.spans[f.floor_id]
            # Entrance steps start at the ground when their floor stands on it.
            on_ground = k.component_type is C.STEPS and ctx.solid_spans[f.floor_id][0] < 0
            lowest = 0.0 if on_ground else base - slab
            if k.z_bottom < lowest - ctx.tol.level or k.z_top > top + ABOVE_FLOOR:
                out.append(fail("ELEMENT_OFF_FLOOR", f"{k.component_id} is above or below its floor.",
                                [k.component_id], [round(base - slab, 3), round(top, 3)], [k.z_bottom, k.z_top]))  # fmt: skip
        if k.host_opening_id and k.host_opening_id not in f.opening_ids:
            out.append(fail("ELEMENT_WRONG_HOST", f"{k.component_id} belongs to an opening on another wall.",
                            [k.component_id, k.host_opening_id]))  # fmt: skip
        if k.material_id not in materials:
            out.append(fail("MATERIAL_UNKNOWN", f"{k.component_id} uses a material that is not defined.",
                            [k.component_id]))  # fmt: skip
    out += elements.mapping(ctx)
    return result("FACADE_MAPPING", out, len(outer) + len(ctx.concept.components) + len(ctx.concept.elements))


def check_model(ctx: Context) -> CheckResult:
    out: list[Finding] = []
    built = {c.source_id for c in ctx.model.components if c.component_type == C.WALL}
    outer = [w for f in ctx.uabm.floors for w in f.walls if w.wall_type is WallType.EXTERNAL]
    for w in outer:
        if w.wall_id not in built:
            out.append(fail("WALL_MISSING", f"{w.wall_id} was not built.", [w.wall_id], critical=True))
    planned = {k.component_id: k for k in ctx.concept.components}
    paths = {f.facade_id: LineString(f.path) for f in ctx.uabm.facades}
    measured = {c.component_id: c for c in ctx.model.components if c.component_type in FACADE_ADDITIONS}
    for cid, k in planned.items():
        c = measured.get(cid)
        if c is None:
            out.append(fail("ELEMENT_MISSING", f"{cid} is in the design but not in the model.", [cid]))
            continue
        if abs(c.bounds_min[2] - k.z_bottom) > 0.05 or abs(c.bounds_max[2] - k.z_top) > 0.05:
            out.append(fail("ELEMENT_WRONG_HEIGHT", f"{cid} was built at the wrong height.", [cid],
                            [k.z_bottom, k.z_top], [round(c.bounds_min[2], 3), round(c.bounds_max[2], 3)]))  # fmt: skip
        section = ctx.model.component_section(cid, (c.bounds_min[2] + c.bounds_max[2]) / 2)
        path = paths.get(k.facade_id)
        if path is not None and not section.is_empty:
            distance = path.distance(section)
            if distance > k.offset + k.projection + 0.05:
                out.append(fail("ELEMENT_DETACHED", f"{cid} stands {distance:.2f} m from its wall.", [cid]))
    out += elements.built_as_planned(ctx)
    return result("FACADE_MAPPING", out, len(outer) + len(planned) + len(ctx.concept.elements))
