"""Rule-based exterior designer.

Reads a reviewed UABM and returns a structured :class:`ExteriorConcept`. It places
additions in the free space around confirmed openings and never moves an opening,
a wall or a level. Approval is not its decision: AACS checks the result.
"""

from __future__ import annotations

import math
from dataclasses import replace

from ai_engine.agents.exterior_design.extensions import Extensions
from ai_engine.agents.exterior_design.styles import GLASS, INTERIOR, METAL, PLINTH, STYLES, Style
from ai_engine.agents.exterior_design.wording import CHOSEN, MOOD, intent
from architecture_engine.facade import opening_range
from architecture_engine.massing import (
    cover_rectangles,
    floor_span,
    outdoor_columns,
    outdoor_parts,
    roof_region,
    sits_on_ground,
)
from architecture_engine.multifloor import missing_vertical
from drawing_engine.detection.text_rules import OPEN_AREA_RX
from shared.contracts.building import UABM, FacadeSegment, Opening
from shared.contracts.common import Assumption, Issue
from shared.contracts.concept import (
    DesignPreferences,
    ExteriorConcept,
    FacadeComponent,
    FacadeTreatment,
    GeneratorInfo,
    MassingElement,
    OpeningMapping,
    RoofSpec,
)
from shared.enums import (
    ComponentType,
    DesignStyle,
    FacadeSide,
    GeneratorKind,
    OpeningType,
    RoofType,
    Severity,
)
from shared.plan_geometry import from_shapely, polygons, strip_on_path, union_of

EDGE = 0.05  # keep additions this far from facade ends
SHADE_OVERLAP = 0.15
SHADE_GAP = 0.05
MAX_PORCH = 4.0  # columns farther out than this belong to something else
WAYS_IN = (OpeningType.DOOR, OpeningType.OPENING)
C = ComponentType


def missing_information(uabm: UABM) -> list[Issue]:
    """Questions that must be answered before a design can be reliable."""
    questions = [
        Issue(code="HEIGHT_UNKNOWN", severity=Severity.ERROR, message=f"{item} is needed.", needs_user=True)
        for item in missing_vertical(uabm)
    ]
    if not uabm.orientation.front_known:
        questions.append(
            Issue(
                code="FRONT_UNKNOWN",
                severity=Severity.ERROR,
                message="Say which side of the building faces the road or is the front.",
                needs_user=True,
            )
        )
    blocking = [i for i in uabm.issues if i.needs_user and i.severity in (Severity.ERROR, Severity.CRITICAL)]
    return questions + blocking


def design(
    uabm: UABM, building_version: int, concept_id: str, style: DesignStyle, prefs: DesignPreferences,
    custom: Style | None = None, generator: GeneratorInfo | None = None,
) -> ExteriorConcept:  # fmt: skip
    """``custom`` replaces the library style, for example with parameters chosen by an AI model."""
    base = custom or STYLES[style]
    if prefs.primary_color:
        base = replace(base, primary=base.primary.model_copy(update={"base_color": prefs.primary_color, "name": f"Plaster {CHOSEN}"}))
    if prefs.accent_color:
        base = replace(base, accent=base.accent.model_copy(update={"base_color": prefs.accent_color, "name": f"{base.accent.texture.capitalize()} {CHOSEN}"}))
    concept = ExteriorConcept(
        concept_id=concept_id,
        project_id=uabm.metadata.project_id,
        building_version=building_version,
        name=f"{base.title} concept",
        style=style,
        design_intent=f"{MOOD[style]}.",
        generator=generator or GeneratorInfo(kind=GeneratorKind.RULE_BASED),
        north_angle=uabm.orientation.north_angle if uabm.orientation.north_known else None,
        front_direction=uabm.orientation.front_direction if uabm.orientation.front_known else None,
        source_refs=list(uabm.metadata.source_file_ids),
    )
    questions = missing_information(uabm)
    if questions:
        concept.status = "NEEDS_INFORMATION"
        concept.unresolved_questions = questions
        return concept
    _Designer(uabm, base, prefs, concept).run()
    return concept


class _Designer:
    def __init__(self, uabm: UABM, style: Style, prefs: DesignPreferences, concept: ExteriorConcept) -> None:
        self.u, self.s, self.p, self.c = uabm, style, prefs, concept
        self.openings = uabm.openings()
        self.count = 0
        self.around = Extensions(uabm, style, prefs, concept)

    def run(self) -> None:
        c, s = self.c, self.s
        c.materials = [
            s.primary, s.secondary, s.accent, s.trim, s.frame, s.door, s.roof, GLASS, INTERIOR, PLINTH,
            METAL,
        ]  # fmt: skip
        c.slab_thickness = self.u.vertical.slab_thickness.value
        c.plinth_height = self.u.vertical.plinth_height.value
        c.floor_finishes = {f.floor_id: self._wall_material(f) for f in self.u.floors}
        self._massing()
        self._opening_mappings()
        towers = {f.floor_id for f in self.u.floors if self.around.build_tower(f)}
        porches = {f.floor_id for f in self.u.floors if self.around.build_porch(f)}
        self._roofs()
        for floor in self.u.floors:
            if floor.floor_id not in porches:
                self._porch(floor)
            self._outside(floor, floor.floor_id in towers)
        for facade in self.u.facades:
            self._facade(facade)
        if self.p.setting:
            self.around.build_setting()
        self._assume()
        c.design_intent = intent(c)

    # -- fabric ----------------------------------------------------------
    def _massing(self) -> None:
        for f in self.u.ordered_floors():
            base, top = floor_span(self.u, f)
            self.c.massing.append(
                MassingElement(
                    massing_id=f"MASS-{f.floor_id}",
                    floor_id=f.floor_id,
                    footprint=f.footprint,
                    base_elevation=round(base, 4),
                    top_elevation=round(top, 4),
                )
            )

    def _opening_mappings(self) -> None:
        for floor in self.u.ordered_floors():
            for o in floor.openings:
                sill, head = self.u.opening_span(o.opening_id)
                is_door = o.opening_type in WAYS_IN
                self.c.opening_mappings.append(
                    OpeningMapping(
                        source_opening_id=o.opening_id,
                        wall_id=o.wall_id,
                        opening_type=o.opening_type,
                        center=o.center,
                        width=o.width,
                        sill_elevation=round(sill, 4),
                        head_elevation=round(head, 4),
                        frame_material_id=self.s.door.material_id if is_door else self.s.frame.material_id,
                        treatment="main entrance" if o.opening_id == self.u.reasoning.main_entrance_id else "standard",
                        panes=self._panes(o, head - sill),
                    )
                )

    def _panes(self, o: Opening, height: float) -> tuple[int, int] | None:
        """Modern styles divide their windows into upright panes."""
        if not self.s.modern or o.opening_type is not OpeningType.WINDOW:
            return None
        return max(2, round(o.width / 0.45)), 3 if height > 1.1 else 2 if height > 0.6 else 1

    def _roofs(self) -> None:
        wanted = self.p.roof_type or self.s.roof_type
        parapet = self._parapet_height()
        slab = self.u.vertical.slab_thickness.value
        n = 0
        for floor in self.u.ordered_floors():
            _, top = floor_span(self.u, floor)
            for poly in roof_region(self.u, floor):
                n += 1
                kind = wanted
                if kind is not RoofType.FLAT and (cover_rectangles(poly) is None or self._touches_taller(floor, poly)):
                    kind = RoofType.FLAT
                    self.c.rationale.append(
                        f"The roof over {floor.name} stays flat: a {wanted.value.lower()} roof does not fit its outline."
                    )
                pitched = kind is not RoofType.FLAT
                x0, y0, x1, y1 = poly.bounds
                self.c.roofs.append(
                    RoofSpec(
                        roof_id=f"ROOF-{n:02d}",
                        floor_id=floor.floor_id,
                        roof_type=kind,
                        outline=[from_shapely(poly)],
                        base_elevation=round(top - slab, 4),
                        thickness=slab,
                        parapet_height=0.0 if pitched else parapet,
                        overhang=0.6 if pitched else 0.0,
                        pitch_degrees=25.0 if pitched else None,
                        ridge_along_x=(x1 - x0) >= (y1 - y0) if pitched else None,
                        material_id=self.s.roof.material_id,
                        parapet_material_id=self._wall_material(floor),
                        open_to=self._walkable(poly),
                    )
                )

    def _walkable(self, poly) -> list:
        """A stair tower and the terrace it opens onto join the roof beside them."""
        a = self.around
        beside = [a.tower.plan.difference(poly), *([a.porch.plan] if a.porch else [])] if a.tower else []
        return [from_shapely(p) for g in beside if g.distance(poly) < 0.01 for p in polygons(g, 0.01)]

    def _touches_taller(self, floor, poly) -> bool:
        """An overhanging roof would cut into a taller part of the building beside it."""
        _, top = floor_span(self.u, floor)
        reach = poly.buffer(0.7)
        return any(
            floor_span(self.u, o)[1] > top + 0.05 and union_of(o.footprint).intersects(reach)
            for o in self.u.floors
            if o is not floor
        )

    def _wall_material(self, floor) -> str:
        return (self.s.secondary if floor.level_index % 2 else self.s.primary).material_id

    def _parapet_height(self) -> float:
        if self.p.parapet_height is not None:
            return self.p.parapet_height
        known = self.u.vertical.parapet_height
        return known.value if known.usable else self.s.parapet

    # -- facades ---------------------------------------------------------
    def _facade(self, f: FacadeSegment) -> None:
        floor = self.u.floor(f.floor_id)
        base, top = floor_span(self.u, floor)
        slab = self.u.vertical.slab_thickness.value
        ceiling = min([top - slab, *(k.z_bottom for k in self.c.components if k.facade_id == f.facade_id)])
        ops = sorted((self._range(f, self.openings[o]) for o in f.opening_ids), key=lambda r: r[1])
        front = f.side is FacadeSide.FRONT
        under = self.around.porch is not None and f.facade_id in self.around.porch.walls
        self.c.facade_treatments.append(
            FacadeTreatment(
                facade_id=f.facade_id,
                wall_ids=f.wall_ids,
                # Whole storeys share a colour so volumes read as volumes. The wall under a portico matches the tower.
                material_id=self.s.stone.material_id if under else self._wall_material(floor),
                note="courtyard face" if f.is_courtyard else (f.side.value.lower() if f.side else ""),
            )
        )  # fmt: skip
        if f.length < 0.6:
            return
        entrance = next((r for r in ops if r[0].opening_id == self.u.reasoning.main_entrance_id), None)
        if entrance:
            self._entrance(f, entrance, base, ceiling)
        if sits_on_ground(self.u, floor) and not f.is_courtyard:
            self._steps(f, ops)
        if self.p.sunshades and not under:
            self._shades(f, ops, ceiling, entrance)
        if f.is_courtyard:
            return
        if self.s.band_projection:
            self._add(C.BAND, f, 0.0, f.length, top - slab, top, self.s.band_projection, self.s.trim.material_id,
                      "Marks the floor line and ties the facades together.")  # fmt: skip
        if self.s.base_course and sits_on_ground(self.u, floor):
            self._base_course(f, ops, base)
        if front and self.s.feature_bay and not f.is_curved:
            self._feature_bay(f, ops, base, ceiling, entrance)
        if front and self.s.fins and not f.is_curved:
            self._fins(f, ops, base, ceiling)
        if front and self.s.screen and not f.is_curved:
            self._screen(f, ops, base, ceiling)
        if not sits_on_ground(self.u, floor):
            self._balconies(f, ops, floor, base)

    def _porch(self, floor) -> None:
        """Columns drawn in front of the house carry a roof. The plan shows the columns, not that roof."""
        columns = outdoor_columns(floor) if sits_on_ground(self.u, floor) else []
        if not columns:
            return
        _, top = floor_span(self.u, floor)
        z1 = top - self.u.vertical.slab_thickness.value
        roof = next((r for r in self.c.roofs if r.floor_id == floor.floor_id and r.pitch_degrees), None)
        if roof:  # stay clear of the eaves
            z1 -= roof.overhang * math.tan(math.radians(roof.pitch_degrees)) + 0.05
        count = f"{len(columns)} free-standing column{'s' if len(columns) > 1 else ''}"
        corners = [p for c in columns for p in c.boundary.exterior]
        built = []
        for f in self.u.facades:
            if f.floor_id != floor.floor_id or f.side is not FacadeSide.FRONT or f.is_curved:
                continue
            (x0, y0), (x1, y1) = f.path[0], f.path[-1]
            ux, uy = (x1 - x0) / f.length, (y1 - y0) / f.length
            along = [(x - x0) * ux + (y - y0) * uy for x, y in corners]
            out = [(x - x0) * uy - (y - y0) * ux for x, y in corners]
            a, b = max(0.0, min(along)), min(f.length, max(along))
            if b - a >= 0.1 and 0.6 <= max(out) <= MAX_PORCH and self._add(
                C.CANOPY, f, a, b, z1 - 0.15, z1, max(out), self.s.trim.material_id,
                f"A roof over the {count} drawn in front of the house.",
            ):  # fmt: skip
                built.append((b - a, max(out)))
        ids = [c.column_id for c in columns]
        names = [t.text.title() for t in floor.labels if OPEN_AREA_RX.search(t.text.upper()) and "PASSAGE" not in t.text.upper()]
        place = names[0] if names else "covered area"
        if built:
            width, depth = sum(w for w, _ in built), max(d for _, d in built)
            text = (
                f"The plan shows {count} ({place}) but no roof over them. A flat roof "
                f"{width:.2f} m wide and up to {depth:.2f} m deep is proposed. It needs structural review."
            )
        else:
            text = f"The plan shows {count} ({place}). No roof fits over them, so they carry nothing."
        self.c.assumptions.append(
            Assumption(assumption_id=f"A-PORCH-{floor.floor_id}", statement=text, critical=True, element_ids=ids)
        )

    def _outside(self, floor, enclosed: bool) -> None:
        """Say which drawn parts the model leaves out, so that nobody takes it for the whole plan."""
        stairs, walls = outdoor_parts(floor)
        if enclosed:
            used = {i for a in self.c.assumptions if a.assumption_id == f"A-TOWER-{floor.floor_id}" for i in a.element_ids}
            stairs, walls = [s for s in stairs if s.stair_id not in used], [w for w in walls if w.wall_id not in used]
        named = [(len(stairs), "stair"), (len(walls), "wall")]
        parts = " and ".join(f"{n} {what}{'s' if n > 1 else ''}" for n, what in named if n)
        if parts:
            self.c.assumptions.append(
                Assumption(
                    assumption_id=f"A-OUTSIDE-{floor.floor_id}", critical=True,
                    statement=f"The plan shows {parts} outside the house. The model leaves {'them' if len(stairs) + len(walls) > 1 else 'it'} out.",
                    element_ids=[s.stair_id for s in stairs] + [w.wall_id for w in walls],
                )
            )  # fmt: skip

    def _range(self, f: FacadeSegment, o: Opening) -> tuple[Opening, float, float, float, float]:
        u0, u1 = opening_range(f, o.center, o.width)
        return o, u0, u1, *self.u.opening_span(o.opening_id)

    def _add(self, kind, f, u0, u1, z0, z1, projection, material, why, offset=0.0, host=None, spacing=None) -> bool:
        u0, u1 = max(0.0, u0), min(f.length, u1)
        if u1 - u0 < 0.05 or z1 - z0 < 0.02 or self._hits_building(f, u0, u1, z0, z1, offset, projection):
            return False
        self.count += 1
        self.c.components.append(
            FacadeComponent(
                component_id=f"{kind.value}-{f.facade_id}-{self.count:03d}",
                component_type=kind,
                facade_id=f.facade_id,
                host_opening_id=host,
                u_start=round(u0, 4),
                u_end=round(u1, 4),
                z_bottom=round(z0, 4),
                z_top=round(z1, 4),
                offset=offset,
                projection=round(projection, 4),
                material_id=material,
                slat_spacing=spacing,
                rationale=why,
            )
        )
        return True

    def _hits_building(self, f, u0, u1, z0, z1, offset, projection) -> bool:
        """True on a party wall or where another wing stands in the way."""
        plan = strip_on_path(f.path, u0, u1, offset, offset + projection)
        if self.around.hits(plan, z0, z1):
            return True
        for floor in self.u.floors:
            base, top = floor_span(self.u, floor)
            if sits_on_ground(self.u, floor):
                base = float("-inf")  # its plinth reaches the ground
            if base < z1 - 0.01 and top > z0 + 0.01:
                if union_of(floor.footprint).intersection(plan).area > max(0.005, 0.03 * plan.area):
                    return True
        return False

    def _clear(self, f: FacadeSegment, u0, u1, z0, z1, depth, ignore=()) -> bool:
        """True when nothing already placed overlaps this box."""
        for k in self.c.components:
            if k.facade_id != f.facade_id or k.component_type in ignore:
                continue
            if k.u_start < u1 and k.u_end > u0 and k.z_bottom < z1 and k.z_top > z0 and k.offset < depth:
                return False
        return True

    def _entrance(self, f, entry, base, ceiling) -> None:
        o, u0, u1, _, head = entry
        if self.around.porch and f.facade_id in self.around.porch.walls:
            return  # the portico marks the way in
        if self.s.portal:
            top = min(head + 0.30, ceiling)
            side = min(0.30, u0 - EDGE, f.length - EDGE - u1, *self._gaps(f, entry))
            if side >= 0.10 and top > head + 0.08:
                self._add(C.PORTAL, f, u0 - side, u1 + side, base, top, 0.35, self.s.accent.material_id,
                          "Frames the main entrance so it reads from the road.", host=o.opening_id)  # fmt: skip
        elif self.s.canopy_depth:
            top = min(head + 0.22, ceiling)
            if top - head > 0.12:
                self._add(C.CANOPY, f, max(EDGE, u0 - 0.4), min(f.length - EDGE, u1 + 0.4), top - 0.12, top,
                          self.s.canopy_depth, self.s.trim.material_id, "Shelters the main entrance.",
                          host=o.opening_id)  # fmt: skip

    def _steps(self, f, ops) -> None:
        """Doors above ground level need a way up. Treads are 0.30 m and risers at most 0.17 m."""
        for o, u0, u1, sill, _ in ops:
            if o.opening_type not in WAYS_IN or o.same_as or sill < 0.10:
                continue
            if self.around.porch and f.facade_id in self.around.porch.walls:
                continue  # the portico floor is level with the door
            risers = math.ceil(sill / 0.17)
            depth = round(0.60 + 0.30 * (risers - 1), 2)  # a landing, then the treads
            if depth > 3.0 or not self._add(
                C.STEPS, f, max(0.0, u0 - 0.2), min(f.length, u1 + 0.2), 0.0, sill, depth, PLINTH.material_id,
                f"{risers} risers climb {sill:.2f} m to {o.tag or o.opening_id}.", host=o.opening_id,
            ):  # fmt: skip
                self.c.assumptions.append(
                    Assumption(
                        assumption_id=f"A-STEPS-{o.opening_id}",
                        statement=f"{o.tag or o.opening_id} is {sill:.2f} m above ground and there is no room for "
                        "straight steps, so none are shown.",
                        element_ids=[o.opening_id],
                    )
                )

    def _gaps(self, f, entry) -> list[float]:
        """Clear distance from the entrance to neighbouring openings."""
        _, u0, u1, *_ = entry
        out = []
        for oid in f.opening_ids:
            if oid != entry[0].opening_id:
                _, a, b, *_ = self._range(f, self.openings[oid])
                out.append(max(a - u1, u0 - b) - 0.02)
        return out or [1.0]

    def _shades(self, f, ops, ceiling, entrance) -> None:
        depth = self._shade_depth(f)
        for i, (o, u0, u1, _, head) in enumerate(ops):
            if o.opening_type is not OpeningType.WINDOW or (entrance and o is entrance[0]):
                continue
            z0 = head + SHADE_GAP
            z1 = z0 + self.s.sunshade_thickness
            if z1 > ceiling:
                continue
            lo, hi = u0 - SHADE_OVERLAP, u1 + SHADE_OVERLAP
            if i and ops[i - 1][2] + SHADE_OVERLAP > lo:
                lo = max(lo, (ops[i - 1][2] + u0) / 2 + 0.01)
            if i + 1 < len(ops) and ops[i + 1][1] - SHADE_OVERLAP < hi:
                hi = min(hi, (ops[i + 1][1] + u1) / 2 - 0.01)
            lo, hi = max(EDGE, lo), min(f.length - EDGE, hi)
            room = self._clearance(f, lo, hi)
            if self._clear(f, lo, hi, z0, z1, depth):
                self._add(C.SUNSHADE, f, lo, hi, z0, z1, min(depth, room), self.s.trim.material_id,
                          "Shades the window and keeps rain off it.", host=o.opening_id)  # fmt: skip

    def _shade_depth(self, f: FacadeSegment) -> float:
        """Deeper shades to the west only when both north and location are known."""
        depth = self.s.sunshade_depth
        known = self.u.orientation.north_known and self.u.site.latitude is not None
        if known and f.compass in ("W", "SW", "NW"):
            return round(depth * 1.25, 3)
        return depth

    def _clearance(self, f: FacadeSegment, u0: float, u1: float) -> float:
        """Free distance in front of part of a facade, so nothing hits another wing."""
        body = union_of(self.u.floor(f.floor_id).footprint)
        for depth in (3.0, 2.0, 1.5, 1.0, 0.75, 0.5, 0.35, 0.2, 0.1):
            if strip_on_path(f.path, u0, u1, 0.0, depth).intersection(body).area < 0.01:
                return depth
        return 0.05

    def _base_course(self, f, ops, base) -> None:
        top = base + self.s.base_course
        cuts = [(u0, u1) for _, u0, u1, z0, _ in ops if z0 < top]
        portals = [
            (k.u_start, k.u_end) for k in self.c.components
            if k.facade_id == f.facade_id and k.component_type is C.PORTAL
        ]  # fmt: skip
        spans = [(0.0, f.length)]
        for a, b in sorted(cuts + portals):
            spans = [p for s0, s1 in spans for p in ((s0, min(s1, a)), (max(s0, b), s1)) if p[1] - p[0] > 0.1]
        for a, b in spans:
            self._add(C.CLADDING, f, a, b, base, top, 0.04, self.s.accent.material_id,
                      "A hard-wearing base where walls meet the ground.")  # fmt: skip

    def _feature_bay(self, f, ops, base, ceiling, entrance) -> None:
        """Clad the widest stretch without openings, preferring the entrance side."""
        portal = next(
            (k for k in self.c.components if k.facade_id == f.facade_id and k.component_type is C.PORTAL), None
        )
        taken = [
            (portal.u_start - 0.02, portal.u_end + 0.02) if portal and o.opening_id == portal.host_opening_id
            else (u0 - 0.35, u1 + 0.35)
            for o, u0, u1, *_ in ops
        ]  # fmt: skip
        bays, last = [], EDGE
        for x, y in [*sorted(taken), (f.length - EDGE, f.length)]:
            if x - last >= 0.6:
                bays.append((last, x))
            last = max(last, y)
        if not bays:
            return
        middle = (entrance[1] + entrance[2]) / 2 if entrance else f.length / 2
        a, b = max(bays, key=lambda s: (min(s[1] - s[0], 2.4), -abs((s[0] + s[1]) / 2 - middle)))
        if b - a > 2.4:
            a, b = (a, a + 2.4) if abs(a - middle) < abs(b - middle) else (b - 2.4, b)
        if self._clear(f, a, b, base, ceiling, 0.05):
            self._add(C.CLADDING, f, a, b, base, ceiling, 0.05, self.s.accent.material_id,
                      "A contrasting bay in the widest blank wall gives the front a focus.")  # fmt: skip

    def _fins(self, f, ops, base, ceiling) -> None:
        for (_, _, end, *_), (_, start, *_) in zip(ops, ops[1:], strict=False):
            if not 0.9 <= start - end <= 4.0:
                continue
            mid = (start + end) / 2
            if self._clear(f, mid - 0.05, mid + 0.05, base, ceiling, 0.25):
                self._add(C.FIN, f, mid - 0.05, mid + 0.05, base, ceiling, 0.25, self.s.trim.material_id,
                          "Divides the front into bays between openings.")  # fmt: skip

    def _screen(self, f, ops, base, ceiling) -> None:
        """A timber screen on blank wall only; it never covers an opening."""
        spans, last = [], EDGE
        for _, u0, u1, *_ in ops:
            spans.append((last, u0 - 0.25))
            last = u1 + 0.25
        spans.append((last, f.length - EDGE))
        a, b = max(spans, key=lambda s: s[1] - s[0])
        bottom = base + max(self.s.base_course, 0.0) + 0.05
        if b - a >= 0.8 and self._clear(f, a, min(b, a + 1.8), bottom, ceiling - 0.1, 0.12):
            self._add(C.SCREEN, f, a, min(b, a + 1.8), bottom, ceiling - 0.1, 0.05, self.s.trim.material_id,
                      "Vertical timber slats add depth and shade to a blank wall.", offset=0.06, spacing=0.12)  # fmt: skip

    def _balconies(self, f, ops, floor, base) -> None:
        """An upper external door needs something to step onto."""
        slab = self.u.vertical.slab_thickness.value
        lower = [union_of(o.footprint) for o in self.u.floors if o.level_index < floor.level_index]
        for o, u0, u1, *_ in ops:
            if o.opening_type not in WAYS_IN:
                continue
            outside = strip_on_path(f.path, u0, u1, 0.05, 1.0)
            if any(g.intersection(outside).area > 0.8 * outside.area for g in lower):
                continue  # opens onto the terrace below
            a, b = max(EDGE, u0 - 0.6), min(f.length - EDGE, u1 + 0.6)
            depth = min(1.2, self._clearance(f, a, b))
            if depth < 0.6:
                continue
            why = f"{o.tag or o.opening_id} opens to the outside on {floor.name.lower()}, so it needs a balcony."
            if self._add(C.BALCONY, f, a, b, base - slab, base, depth, self.s.trim.material_id, why, host=o.opening_id):
                self._add(C.RAILING, f, a, b, base, base + 1.05, depth, self.s.frame.material_id,
                          "Guards the balcony edge.", host=o.opening_id)  # fmt: skip
                self.c.assumptions.append(
                    Assumption(
                        assumption_id=f"A-BALCONY-{o.opening_id}",
                        statement=f"A {depth:.1f} m balcony is proposed outside {o.tag or o.opening_id}; the drawings do "
                        "not show one. It needs structural review.",
                        critical=True,
                        element_ids=[o.opening_id],
                    )
                )

    # -- assumptions -----------------------------------------------------
    def _assume(self) -> None:
        c = self.c
        c.assumptions.append(
            Assumption(
                assumption_id="A-ROOF",
                statement="The drawings give no roof construction. The roof form shown is a proposal.",
                critical=True,
                element_ids=[r.roof_id for r in c.roofs],
            )
        )
        if any(r.parapet_height for r in c.roofs) and not self.u.vertical.parapet_height.usable:
            c.assumptions.append(
                Assumption(
                    assumption_id="A-PARAPET",
                    statement=f"Parapet height of {self._parapet_height():.2f} m is a proposal.",
                    element_ids=[r.roof_id for r in c.roofs if r.parapet_height],
                )
            )
        if not self.u.orientation.north_known:
            c.assumptions.append(
                Assumption(
                    assumption_id="A-NORTH",
                    statement="North is unknown, so no shading was sized for the sun.",
                )
            )
        shape = (self.u.building.shape or "").replace("_", "-").lower()
        c.rationale += [
            f"The design follows the {shape} outline; every facade maps to its own external walls.",
            f"All {len(c.opening_mappings)} openings keep their drawn position and size.",
        ]
        voids = [v for f in self.u.floors for v in f.voids if v.open_to_sky]
        if voids:
            c.rationale.append("The courtyard or shaft stays open to the sky." if len(voids) == 1
                               else f"All {len(voids)} courtyards and shafts stay open to the sky.")


__all__ = ["design", "missing_information"]
