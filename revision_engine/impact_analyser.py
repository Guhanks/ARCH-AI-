"""What a revision changed, measured on the two built models.

``selected`` comes from the design documents: the parts the edit was meant to touch.
``changed``, ``added`` and ``removed`` come from geometry hashes and material
definitions of the finished solids. A part that changed without being selected is
reported as unexpected and must be looked at.
"""

from __future__ import annotations

from shared.contracts.concept import ExteriorConcept
from shared.contracts.export import RevisionImpact
from shared.contracts.model import ModelManifest
from shared.enums import ComponentType as C

WRAPS = {C.BAND, C.CLADDING}  # these run round a corner, so the one next to a changed one ends differently
GROUND = {C.PAVING, C.LAWN, C.KERB, C.ROAD}  # these stop where something stands on them


def selected(before: ExteriorConcept, after: ExteriorConcept, manifests: list[ModelManifest]) -> set[str]:
    """Model component IDs that the differences between two designs refer to."""
    out: set[str] = set()
    old_t = {t.facade_id: t for t in before.facade_treatments}
    walls_after: dict[str, str] = {w: t.material_id for t in reversed(after.facade_treatments) for w in t.wall_ids}
    walls_before = {w: t.material_id for t in reversed(before.facade_treatments) for w in t.wall_ids}
    for t in after.facade_treatments:
        if t.facade_id not in old_t or old_t[t.facade_id].material_id != t.material_id:
            out |= {f"WALL-{w}" for w in t.wall_ids if walls_after[w] != walls_before.get(w)}
    sources = {
        floor for floor in {*before.floor_finishes, *after.floor_finishes}
        if before.floor_finishes.get(floor) != after.floor_finishes.get(floor)
    }  # fmt: skip
    old_k, new_k = ({k.component_id: k for k in c.components} for c in (before, after))
    out |= {i for i in {*old_k, *new_k} if old_k.get(i) != new_k.get(i)}
    runs = {(k.component_type, k.z_bottom, k.z_top) for x in (old_k, new_k) for i, k in x.items()
            if i in out and k.component_type in WRAPS}  # fmt: skip
    out |= {k.component_id for k in after.components if (k.component_type, k.z_bottom, k.z_top) in runs}
    old_e, new_e = ({e.element_id: e for e in c.elements} for c in (before, after))
    moved = {i for i in {*old_e, *new_e} if old_e.get(i) != new_e.get(i)}
    out |= moved
    if moved:
        out |= {i for i, e in new_e.items() if e.component_type in GROUND}
    out |= {f"COLUMN-{i}" for i in {*before.column_finishes, *after.column_finishes}
            if before.column_finishes.get(i) != after.column_finishes.get(i)}  # fmt: skip
    old_r, new_r = ({r.roof_id: r for r in c.roofs} for c in (before, after))
    roofs = {i for i in {*old_r, *new_r} if old_r.get(i) != new_r.get(i)}
    old_m, new_m = ({m.material_id: m for m in c.materials} for c in (before, after))
    repainted = {i for i in {*old_m, *new_m} if old_m.get(i) != new_m.get(i)}
    frames = {
        m.source_opening_id for m in after.opening_mappings
        if m.frame_material_id != next(
            (o.frame_material_id for o in before.opening_mappings if o.source_opening_id == m.source_opening_id), None)
    }  # fmt: skip
    for manifest in manifests:
        for r in manifest.components:
            floor_fabric = r.component_type in ("SLAB", "COLUMN") and r.floor_id in sources
            if floor_fabric or r.source_id in roofs or r.source_id in frames or r.material_id in repainted:
                out.add(r.component_id)
    return out


def compare(before: ModelManifest, after: ModelManifest, chosen: set[str]) -> RevisionImpact:
    old, new = ({r.component_id: r for r in m.components} for m in (before, after))
    paint_old, paint_new = ({m.material_id: m for m in x.materials} for x in (before, after))

    def same(i: str) -> bool:
        a, b = old[i], new[i]
        return a.geometry_hash == b.geometry_hash and _look(paint_old, a) == _look(paint_new, b)

    changed = sorted(i for i in old.keys() & new.keys() if not same(i))
    added, removed = sorted(new.keys() - old.keys()), sorted(old.keys() - new.keys())
    moved = {*changed, *added, *removed}
    return RevisionImpact(
        selected=sorted(chosen),
        changed=changed,
        added=added,
        removed=removed,
        unchanged_count=len(old.keys() & new.keys()) - len(changed),
        unexpected=sorted(moved - chosen),
    )


def _look(materials: dict, record) -> tuple:
    m = materials.get(record.material_id)
    if m is None:
        return (record.material_id,)
    return m.base_color.upper(), m.texture, m.roughness, m.metallic, m.transmission


def analyse(
    before: ExteriorConcept, after: ExteriorConcept, model_before: ModelManifest, model_after: ModelManifest
) -> RevisionImpact:
    return compare(model_before, model_after, selected(before, after, [model_before, model_after]))
