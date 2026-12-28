"""Builds the editable model: one closed solid per component, none sharing volume."""

from __future__ import annotations

from geometry_engine.kernel.additions import build_additions
from geometry_engine.kernel.elements import build_elements
from geometry_engine.kernel.fabric import build_fabric
from geometry_engine.kernel.model import Assembly, BuiltModel, Part, finish
from geometry_engine.kernel.roofs import build_roofs
from shared.contracts.building import UABM
from shared.contracts.concept import ExteriorConcept


class CannotBuild(ValueError):
    """The approved design does not contain enough information to build from."""


def build_model(uabm: UABM, concept: ExteriorConcept, model_id: str) -> BuiltModel:
    if concept.status != "PROPOSED" or not concept.massing:
        raise CannotBuild("The design still needs information, so there is nothing to build yet.")
    asm = Assembly(frozenset(m.material_id for m in concept.materials))
    build_fabric(asm, uabm, concept)
    build_roofs(asm, uabm, concept)
    build_elements(asm, concept)
    build_additions(asm, uabm, concept)
    return finish(asm, model_id=model_id, uabm=uabm, concept=concept)


__all__ = ["BuiltModel", "CannotBuild", "Part", "build_model"]
