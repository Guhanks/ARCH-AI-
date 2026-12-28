"""Free-standing proposals: stair tower, portico and setting, built from the blocks in the design."""

from __future__ import annotations

from manifold3d import Manifold

from geometry_engine.kernel.model import Assembly, Part
from geometry_engine.kernel.solids import hull, prism, union
from shared.contracts.concept import Block, ExteriorConcept
from shared.plan_geometry import to_shapely


def solid_of(block: Block) -> Manifold:
    if block.outline is None:
        return hull(block.points)
    return prism(to_shapely(block.outline), block.z_bottom, block.z_top)


def build_elements(asm: Assembly, concept: ExteriorConcept) -> None:
    for e in concept.elements:
        solid = union(solid_of(b) for b in e.blocks)
        if e.cuts:
            solid = solid - union(solid_of(b) for b in e.cuts)
        asm.add(
            Part(
                component_id=e.element_id, component_type=e.component_type, name=e.name, solid=solid,
                material_id=e.material_id, origin_type=e.origin_type, source_id=e.element_id, floor_id=e.floor_id,
            )
        )  # fmt: skip
