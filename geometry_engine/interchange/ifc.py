"""IFC4 writer. Geometry is exported as finished shapes; walls already have their openings cut."""

from __future__ import annotations

import uuid

import ifcopenshell
import ifcopenshell.api.aggregate
import ifcopenshell.api.context
import ifcopenshell.api.geometry
import ifcopenshell.api.georeference
import ifcopenshell.api.project
import ifcopenshell.api.pset
import ifcopenshell.api.root
import ifcopenshell.api.spatial
import ifcopenshell.api.style
import ifcopenshell.api.unit
import ifcopenshell.guid

from geometry_engine.kernel.model import BuiltModel, Part
from geometry_engine.textures import srgb_to_linear
from shared.contracts.building import UABM
from shared.enums import ComponentType as C

CLASSES: dict[str, tuple[str, str | None]] = {
    C.WALL: ("IfcWall", "SOLIDWALL"),
    C.SLAB: ("IfcSlab", "FLOOR"),
    C.ROOF: ("IfcSlab", "ROOF"),
    C.COLUMN: ("IfcColumn", "COLUMN"),
    C.PLINTH: ("IfcSlab", "BASESLAB"),
    C.PARAPET: ("IfcWall", "PARAPET"),
    C.COPING: ("IfcCovering", "ROOFING"),
    C.SUNSHADE: ("IfcShadingDevice", "SHUTTER"),
    C.CLADDING: ("IfcCovering", "CLADDING"),
    C.BAND: ("IfcCovering", "MOLDING"),
    C.FIN: ("IfcShadingDevice", "USERDEFINED"),
    C.SCREEN: ("IfcShadingDevice", "USERDEFINED"),
    C.CANOPY: ("IfcShadingDevice", "AWNING"),
    C.PORTAL: ("IfcBuildingElementProxy", None),
    C.BALCONY: ("IfcSlab", "FLOOR"),
    C.RAILING: ("IfcRailing", "GUARDRAIL"),
    C.STEPS: ("IfcStair", "STRAIGHT_RUN_STAIR"),
    C.STAIR_WALL: ("IfcWall", "SOLIDWALL"),
    C.STAIR_ROOF: ("IfcSlab", "ROOF"),
    C.STAIR: ("IfcStair", "HALF_TURN_STAIR"),
    C.GLAZING: ("IfcWindow", "WINDOW"),
    C.PORCH_FLOOR: ("IfcSlab", "FLOOR"),
    C.PORCH_ROOF: ("IfcSlab", "ROOF"),
    C.PIER: ("IfcColumn", "PILASTER"),
    C.LIGHT: ("IfcLightFixture", "POINTSOURCE"),
    C.BOUNDARY_WALL: ("IfcWall", "SOLIDWALL"),
    C.GATE: ("IfcRailing", "USERDEFINED"),
    C.PAVING: ("IfcCivilElement", None),
    C.LAWN: ("IfcGeographicElement", "TERRAIN"),
    C.KERB: ("IfcCivilElement", None),
    C.ROAD: ("IfcCivilElement", None),
}


def _class(part: Part) -> tuple[str, str | None]:
    if part.component_type is C.DOOR:
        return ("IfcDoor", "DOOR") if part.component_id.endswith("-LEAF") else ("IfcMember", "MEMBER")
    if part.component_type is C.WINDOW:
        return ("IfcPlate", "SHEET") if part.component_id.endswith("-GLASS") else ("IfcWindow", "WINDOW")
    return CLASSES[part.component_type]


def _guid(*names: str) -> str:
    """The same component keeps the same GlobalId in every export."""
    return ifcopenshell.guid.compress(uuid.uuid5(uuid.NAMESPACE_URL, "/".join(("aiea", *names))).hex)


def write_ifc(model: BuiltModel, uabm: UABM) -> bytes:
    api = ifcopenshell.api
    f = api.project.create_file(version="IFC4")
    m = model.manifest
    project = api.root.create_entity(f, "IfcProject", name=uabm.metadata.name)
    project.GlobalId = _guid(m.project_id)
    metre = api.unit.add_si_unit(f, unit_type="LENGTHUNIT")
    api.unit.assign_unit(f, units=[metre, api.unit.add_si_unit(f, unit_type="AREAUNIT"),
                                   api.unit.add_si_unit(f, unit_type="VOLUMEUNIT"),
                                   api.unit.add_si_unit(f, unit_type="PLANEANGLEUNIT")])  # fmt: skip
    root = api.context.add_context(f, context_type="Model")
    body = api.context.add_context(f, "Model", "Body", "MODEL_VIEW", parent=root)
    if m.north_angle is not None:
        api.georeference.edit_true_north(f, true_north=m.north_angle - 90)
    site = api.root.create_entity(f, "IfcSite", name="Site")
    building = api.root.create_entity(f, "IfcBuilding", name=uabm.metadata.name)
    api.aggregate.assign_object(f, products=[site], relating_object=project)
    api.aggregate.assign_object(f, products=[building], relating_object=site)
    storeys = {}
    for floor in uabm.ordered_floors():
        s = api.root.create_entity(f, "IfcBuildingStorey", name=floor.name)
        s.GlobalId = _guid(m.project_id, floor.floor_id)
        s.Elevation = uabm.vertical.level(floor.floor_id).elevation.value
        api.aggregate.assign_object(f, products=[s], relating_object=building)
        storeys[floor.floor_id] = s
    styles = {}
    for mat in model.materials:
        style = api.style.add_style(f, name=mat.name)
        r, g, b = srgb_to_linear(mat.base_color)
        api.style.add_surface_style(f, style=style, attributes={
            "SurfaceColour": {"Name": mat.material_id, "Red": r, "Green": g, "Blue": b},
            "Transparency": 0.55 if mat.transmission else 0.0})  # fmt: skip
        styles[mat.material_id] = style
    contents: dict[str, list] = {}
    for part in model.parts:
        ifc_class, kind = _class(part)
        e = api.root.create_entity(f, ifc_class, predefined_type=kind, name=part.name)
        e.GlobalId = _guid(m.project_id, part.component_id)
        if hasattr(e, "Tag"):
            e.Tag = part.component_id
        if kind == "USERDEFINED":
            e.ObjectType = part.component_type.value
        api.geometry.edit_object_placement(f, product=e)
        rep = api.geometry.add_mesh_representation(
            f, body, vertices=[part.mesh.vertices.tolist()], faces=[part.mesh.faces.tolist()]
        )
        api.style.assign_representation_styles(f, shape_representation=rep, styles=[styles[part.material_id]])
        api.geometry.assign_representation(f, product=e, representation=rep)
        pset = api.pset.add_pset(f, product=e, name="AIEA_Provenance")
        api.pset.edit_pset(f, pset=pset, properties={
            "ComponentId": part.component_id, "ComponentType": part.component_type.value, "SourceId": part.source_id,
            "OriginType": part.origin_type.value, "MaterialId": part.material_id, "ModelId": m.model_id})  # fmt: skip
        contents.setdefault(part.floor_id, []).append(e)
    for floor_id, items in contents.items():
        # The setting belongs to the site, not to a storey.
        api.spatial.assign_container(f, products=items, relating_structure=storeys[floor_id] if floor_id else site)
    return f.to_string().encode()
