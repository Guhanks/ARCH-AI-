"""DXF to :class:`DrawingPrimitives`.

Blocks are expanded because doors and windows are almost always blocks. The
outermost block name and insert are kept on every primitive so detection can use
them. Coordinates stay in drawing units.
"""

from __future__ import annotations

import io
import math
from collections import Counter
from collections.abc import Iterable

import ezdxf
from ezdxf import path as dxf_path
from ezdxf import recover
from ezdxf.entities import DXFEntity
from ezdxf.math import Vec3

from drawing_engine.ingestion.file_classifier import UnsupportedFile
from shared.constants import INSUNITS
from shared.contracts.drawing import (
    ArcPrimitive,
    DimensionPrimitive,
    DrawingPrimitives,
    HatchPrimitive,
    InsertPrimitive,
    LinePrimitive,
    TextPrimitive,
)

MAX_BLOCK_DEPTH = 8
MAX_PRIMITIVES = 400_000


def read_dxf(data: bytes) -> DrawingPrimitives:
    try:
        doc, auditor = recover.read(io.BytesIO(data))
    except (ezdxf.DXFError, OSError, ValueError) as exc:
        raise UnsupportedFile(f"The DXF file could not be read: {exc}") from exc
    unit = INSUNITS.get(int(doc.header.get("$INSUNITS", 0) or 0))
    out = DrawingPrimitives(
        source_kind="DXF",
        unit_name=unit[0] if unit else None,
        metres_per_unit=unit[1] if unit else None,
    )
    reader = _Reader(doc, out)
    reader.walk(doc.modelspace(), layer=None, block=None, insert_id=None, depth=0)
    out.skipped = dict(reader.skipped)
    if auditor.has_errors:
        out.skipped["file errors repaired"] = len(auditor.errors)
    return out


class _Reader:
    def __init__(self, doc, out: DrawingPrimitives) -> None:
        self.doc = doc
        self.out = out
        self.skipped: Counter[str] = Counter()
        self._serial = 0
        self._hidden = {
            layer.dxf.name.lower()
            for layer in doc.layers
            if layer.is_off() or layer.is_frozen()
        }

    def walk(
        self,
        entities: Iterable[DXFEntity],
        layer: str | None,
        block: str | None,
        insert_id: str | None,
        depth: int,
    ) -> None:
        for e in entities:
            own = e.dxf.get("layer", "0")
            # Entities on layer 0 inside a block take the layer of the insert.
            name = layer if (layer and own == "0") else own
            if name.lower() in self._hidden or e.dxf.get("invisible", 0):
                self.skipped["on hidden layers"] += 1
                continue
            if self._serial > MAX_PRIMITIVES:
                raise UnsupportedFile(
                    "The drawing has more than 400,000 elements. Purge it or export only the plans."
                )
            self._convert(e, name, block, insert_id, depth)

    # -- identifiers -----------------------------------------------------
    def _id(self, e: DXFEntity) -> str:
        self._serial += 1
        handle = e.dxf.get("handle") or "v"
        return f"{handle}.{self._serial}"

    # -- conversion ------------------------------------------------------
    def _convert(self, e, layer: str, block, insert_id, depth: int) -> None:
        kind = e.dxftype()
        tag = {"layer": layer, "block": block, "insert_id": insert_id}
        if kind == "LINE":
            self._line(e, e.dxf.start, e.dxf.end, tag)
        elif kind in ("ARC", "CIRCLE"):
            self._arc(e, tag)
        elif kind in ("LWPOLYLINE", "POLYLINE", "MLINE"):
            try:
                self.walk(e.virtual_entities(), layer, block, insert_id, depth)
            except (ezdxf.DXFError, ValueError):
                self.skipped[kind] += 1
        elif kind in ("ELLIPSE", "SPLINE"):
            self._flattened(e, tag)
        elif kind in ("TEXT", "ATTRIB"):
            self._text(e, e.dxf.text, e.dxf.get("height", 1.0), tag)
        elif kind == "MTEXT":
            self._text(e, e.plain_text(), e.dxf.get("char_height", 1.0), tag)
        elif kind == "INSERT":
            self._insert(e, layer, block, insert_id, depth)
        elif kind == "DIMENSION":
            self._dimension(e, layer)
        elif kind == "HATCH":
            self._hatch(e, layer)
        elif kind in ("SOLID", "TRACE", "3DFACE"):
            pts = [(v.x, v.y) for v in e.wcs_vertices()]
            if len(pts) >= 3:
                self.out.hatches.append(
                    HatchPrimitive(id=self._id(e), boundary=pts, pattern="SOLID", layer=layer)
                )
        elif kind == "ATTDEF":
            pass
        else:
            self.skipped[kind] += 1

    def _line(self, e, a: Vec3, b: Vec3, tag) -> None:
        if a.x == b.x and a.y == b.y:
            return
        self.out.lines.append(
            LinePrimitive(id=self._id(e), p0=(a.x, a.y), p1=(b.x, b.y), **tag)
        )

    def _arc(self, e, tag) -> None:
        center = e.ocs().to_wcs(e.dxf.center)
        if e.dxftype() == "CIRCLE":
            start, end = 0.0, 360.0
        else:
            start, end = e.dxf.start_angle, e.dxf.end_angle
            if e.dxf.extrusion.z < 0:  # mirrored block: angles run the other way
                start, end = 180 - end, 180 - start
        self.out.arcs.append(
            ArcPrimitive(
                id=self._id(e),
                center=(center.x, center.y),
                radius=abs(e.dxf.radius),
                start_angle=start % 360,
                end_angle=360.0 if end == 360.0 else end % 360,
                **tag,
            )
        )

    def _flattened(self, e, tag) -> None:
        try:
            path = dxf_path.make_path(e)
            size = max((path.end - path.start).magnitude, 1e-6)
            pts = list(path.flattening(distance=max(size * 1e-3, 1e-6)))
        except (ezdxf.DXFError, ValueError, TypeError, ZeroDivisionError):
            self.skipped[e.dxftype()] += 1
            return
        for a, b in zip(pts, pts[1:], strict=False):
            self._line(e, a, b, tag)

    def _text(self, e, text: str, height: float, tag) -> None:
        text = (text or "").strip()
        if not text:
            return
        if e.dxftype() == "MTEXT":
            pos = e.dxf.insert
            rotation = e.get_rotation()
        else:
            _, pos, align = e.get_placement()
            pos = e.ocs().to_wcs(align or pos)
            rotation = e.dxf.get("rotation", 0.0)
        self.out.texts.append(
            TextPrimitive(
                id=self._id(e),
                text=text,
                position=(pos.x, pos.y),
                height=abs(height),
                rotation=rotation,
                **tag,
            )
        )

    def _insert(self, e, layer, block, insert_id, depth: int) -> None:
        if depth >= MAX_BLOCK_DEPTH:
            self.skipped["blocks nested too deeply"] += 1
            return
        name = e.dxf.name
        for ref in e.multi_insert() if e.mcount > 1 else (e,):
            pos = ref.ocs().to_wcs(ref.dxf.insert)
            this_id = insert_id
            if insert_id is None:
                this_id = self._id(e)
                self.out.inserts.append(
                    InsertPrimitive(
                        id=this_id,
                        name=name,
                        position=(pos.x, pos.y),
                        rotation=ref.dxf.get("rotation", 0.0),
                        scale=(ref.dxf.get("xscale", 1.0), ref.dxf.get("yscale", 1.0)),
                        layer=layer,
                    )
                )
            try:
                children = list(ref.virtual_entities())
            except (ezdxf.DXFError, ValueError):
                self.skipped["blocks that failed to expand"] += 1
                continue
            self.walk(children, layer, block or name, this_id, depth + 1)
            self.walk(ref.attribs, layer, block or name, this_id, depth + 1)

    def _dimension(self, e, layer: str) -> None:
        # Only linear and aligned dimensions carry a length usable for scale checks.
        if (e.dxf.get("dimtype", 0) & 7) not in (0, 1):
            self.skipped["non-linear dimensions"] += 1
            return
        try:
            measured = float(e.get_measurement())
        except (TypeError, ValueError, ezdxf.DXFError):
            self.skipped["unreadable dimensions"] += 1
            return
        label = e.dxf.get("text", "") or None
        if label in (None, "", " ", "<>"):
            label = self._dimension_label(e)
        elif "<>" in label:
            label = None
        p0, p1 = e.dxf.defpoint2, e.dxf.defpoint3
        self.out.dimensions.append(
            DimensionPrimitive(
                id=self._id(e),
                p0=(p0.x, p0.y),
                p1=(p1.x, p1.y),
                measured=abs(measured),
                label=label,
                layer=layer,
            )
        )

    def _dimension_label(self, e) -> str | None:
        """The text AutoCAD actually drew, taken from the dimension's block."""
        try:
            for child in e.virtual_entities():
                if child.dxftype() == "MTEXT":
                    return child.plain_text().strip() or None
                if child.dxftype() == "TEXT":
                    return child.dxf.text.strip() or None
        except (ezdxf.DXFError, ValueError):
            pass
        return None

    def _hatch(self, e, layer: str) -> None:
        pattern = "SOLID" if e.dxf.get("solid_fill", 0) else e.dxf.get("pattern_name", "HATCH")
        try:
            paths = list(dxf_path.from_hatch(e))
        except (ezdxf.DXFError, ValueError):
            self.skipped["HATCH"] += 1
            return
        for path in paths:
            box = max((path.end - path.start).magnitude, 1.0)
            pts = [(v.x, v.y) for v in path.flattening(distance=box * 1e-2)]
            if len(pts) >= 3 and _area(pts) > 0:
                self.out.hatches.append(
                    HatchPrimitive(id=self._id(e), boundary=pts, pattern=pattern, layer=layer)
                )


def _area(pts) -> float:
    return abs(
        sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1], strict=True)) / 2
    ) if not math.isnan(pts[0][0]) else 0.0
