"""Suggest what each CAD layer contains.

Layer names differ between offices, so these are suggestions the user confirms.
"""

from __future__ import annotations

import re
from collections import defaultdict

from shared.contracts.drawing import DrawingPrimitives, LayerInfo
from shared.enums import LayerRole

# Order matters: the first match wins, so specific names come before general ones.
_RULES: list[tuple[LayerRole, str]] = [
    (LayerRole.IGNORE, r"defpoint|viewport|vport|title|border|sheet|logo|revision|xref|noplot"),
    (LayerRole.DIMENSION, r"\bdims?\b|dimension|a-?dims?"),
    (LayerRole.TEXT, r"\btxt\b|text|anno|label|room.?name|\btag|\bnote"),
    (LayerRole.HATCH, r"hatch|poche|\bpatt|\bfill"),
    (LayerRole.NORTH, r"north|compass"),
    (LayerRole.GRID, r"\bgrid|\baxis|\baxes|cent(er|re).?line|\bcl\b"),
    (LayerRole.STAIR, r"stair|\bsteps?\b|strs"),
    (LayerRole.COLUMN, r"column|\bcols?\b|pillar|\brcc\b"),
    (LayerRole.VOID, r"\bvoid|\bots\b|open.?to.?sky|cut.?out|courtyard|\bshaft|\bduct"),
    (LayerRole.ROAD, r"\broad|street"),
    (LayerRole.SITE, r"\bsite|\bplot\b|boundary|compound|property|setback"),
    (LayerRole.DOOR, r"door|\bdr\b|\bdoo"),
    (LayerRole.WINDOW, r"window|\bwin(d|s)?\b|glaz|ventilat"),
    (
        LayerRole.FURNITURE,
        r"furn|fixt|sanit|plumb|toilet|kitchen|elec|light|\bcars?\b|vehicle|tree|plant|landsc|\bappl",
    ),
    (LayerRole.WALL, r"wall|brick|masonry|\bwl\b|partition"),
]
_COMPILED = [(role, re.compile(pattern)) for role, pattern in _RULES]


def _normalise(name: str) -> str:
    # "A-WALL_EXT$0" -> "a wall ext 0": word boundaries then work as expected.
    spaced = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)
    return re.sub(r"[^a-z0-9]+", " ", spaced.lower()).strip()


def role_from_name(name: str) -> tuple[LayerRole, float, str]:
    text = _normalise(name)
    for role, rx in _COMPILED:
        m = rx.search(text)
        if m:
            return role, 0.9, f"name contains '{m.group(0).strip()}'"
    return LayerRole.UNKNOWN, 0.0, "name not recognised"


def summarise_layers(prims: DrawingPrimitives) -> list[LayerInfo]:
    counts: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    for line in prims.lines:
        counts[line.layer][0] += 1
    for arc in prims.arcs:
        counts[arc.layer][1] += 1
    for text in prims.texts:
        counts[text.layer][2] += 1
    for item in (*prims.hatches, *prims.dimensions):
        counts[item.layer]  # make sure the layer is listed

    infos = []
    for name, (lines, arcs, texts) in sorted(counts.items()):
        role, conf, reason = role_from_name(name)
        if role is LayerRole.UNKNOWN:
            role, conf, reason = _from_content(lines, arcs, texts)
        infos.append(
            LayerInfo(
                name=name,
                line_count=lines,
                arc_count=arcs,
                text_count=texts,
                suggested_role=role,
                confidence=conf,
                reason=reason,
            )
        )
    return infos


def _from_content(lines: int, arcs: int, texts: int) -> tuple[LayerRole, float, str]:
    if texts and not lines and not arcs:
        return LayerRole.TEXT, 0.8, "contains only text"
    return LayerRole.UNKNOWN, 0.0, "name not recognised; please choose"


#: Block-name patterns that override the layer, because blocks often sit on layer 0.
_BLOCKS = [
    (LayerRole.NORTH, re.compile(r"north|compass|\bn arrow")),
    (LayerRole.DOOR, re.compile(r"door|\bdr\b|^d ?\d+")),
    (LayerRole.WINDOW, re.compile(r"window|\bwin|^w ?\d+|ventilat|^v ?\d+")),
    (LayerRole.COLUMN, re.compile(r"column|\bcol\b")),
    (LayerRole.STAIR, re.compile(r"stair")),
]


def role_from_block(name: str | None) -> LayerRole | None:
    if not name:
        return None
    text = _normalise(name)
    for role, rx in _BLOCKS:
        if rx.search(text):
            return role
    return None


class RoleMap:
    """Resolves the role of a primitive from its own shape, the confirmed layers and its block name."""

    def __init__(self, roles: dict[str, LayerRole], elements: dict[str, LayerRole] | None = None) -> None:
        self._roles = roles
        self._elements = elements or {}

    @classmethod
    def build(
        cls, layers: list[LayerInfo], confirmed: dict[str, LayerRole], elements: dict[str, LayerRole] | None = None
    ) -> RoleMap:
        roles = {info.name: info.suggested_role for info in layers}
        roles.update(confirmed)
        return cls(roles, elements)

    def element(self, item) -> LayerRole:
        """Role of one line, arc or text. What its shape shows wins over its layer."""
        return self._elements.get(item.id) or self.of(item.layer, item.block)

    def of(self, layer: str, block: str | None = None) -> LayerRole:
        role = self._roles.get(layer, LayerRole.UNKNOWN)
        if role in (LayerRole.IGNORE, LayerRole.FURNITURE):
            return role
        by_block = role_from_block(block)
        return by_block or role

    def has(self, role: LayerRole) -> bool:
        return role in self._roles.values()
