"""Vector PDF (as plotted by AutoCAD) to :class:`DrawingPrimitives`.

Units are PDF points with Y flipped to point up. AutoCAD layers arrive as
optional-content groups. When a PDF has none, each pen (colour and width) becomes
a pseudo-layer, which usually separates walls from everything else.

SHX text is plotted as strokes, but AutoCAD also adds an "AutoCAD SHX Text"
annotation holding the real string; those are read as text.
"""

from __future__ import annotations

import math

import numpy as np
import pymupdf

from drawing_engine.ingestion.file_classifier import UnsupportedFile
from shared.contracts.drawing import (
    ArcPrimitive,
    DrawingPrimitives,
    HatchPrimitive,
    LinePrimitive,
    TextPrimitive,
)

TEXT_LAYER = "PDF TEXT"
MIN_VECTOR_ITEMS = 20
MAX_PRIMITIVES = 400_000


class NoVectorContent(UnsupportedFile):
    """The page is a scanned image; the raster path has to handle it."""


def page_count(data: bytes) -> int:
    with _open(data) as doc:
        return doc.page_count


def _open(data: bytes) -> pymupdf.Document:
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:  # pymupdf raises several unrelated types
        raise UnsupportedFile(f"The PDF could not be opened: {exc}") from exc
    if doc.needs_pass:
        raise UnsupportedFile("The PDF is password protected. Export it without a password.")
    return doc


def render_page(data: bytes, page: int = 0, dpi: int = 200) -> bytes:
    """Rasterise one page to PNG, used for scanned PDFs."""
    with _open(data) as doc:
        return doc[page].get_pixmap(dpi=dpi).tobytes("png")


def read_pdf(data: bytes, page: int = 0) -> DrawingPrimitives:
    with _open(data) as doc:
        if page >= doc.page_count:
            raise UnsupportedFile(f"The PDF has only {doc.page_count} page(s).")
        pg = doc[page]
        if pg.rotation:
            pg.remove_rotation()
        height = pg.rect.height
        out = DrawingPrimitives(source_kind="PDF_VECTOR", unit_name="point")
        reader = _PageReader(out, height, pg.rect)
        drawings = pg.get_drawings()
        if sum(len(d["items"]) for d in drawings) < MIN_VECTOR_ITEMS:
            raise NoVectorContent(
                "This PDF page has no usable vector linework; it looks like a scan."
            )
        has_layers = any(d.get("layer") for d in drawings)
        for d in drawings:
            reader.drawing(d, has_layers)
        reader.texts(pg)
        out.skipped = {k: v for k, v in reader.skipped.items() if v}
        return out


class _PageReader:
    def __init__(self, out: DrawingPrimitives, height: float, rect) -> None:
        self.out = out
        self.h = height
        self.page_area = rect.width * rect.height
        self.serial = 0
        self.skipped = {"page background": 0, "tiny filled shapes": 0}

    def _id(self) -> str:
        self.serial += 1
        if self.serial > MAX_PRIMITIVES:
            raise UnsupportedFile("The PDF page has more than 400,000 elements.")
        return f"p{self.serial}"

    def _pt(self, p) -> tuple[float, float]:
        return (float(p[0]), self.h - float(p[1]))

    def drawing(self, d: dict, has_layers: bool) -> None:
        layer = (d.get("layer") or "").strip()
        if not layer:
            layer = "NO LAYER" if has_layers else _pen_name(d)
        stroked = "s" in d["type"]
        chains = self._chains(d["items"])
        if not stroked:
            self._fill(chains, layer)
            return
        for chain in chains:
            self._stroke(chain, layer)
        if d["type"] == "fs":
            self._fill(chains, layer)

    def _chains(self, items) -> list[list[tuple[str, list[tuple[float, float]]]]]:
        """Split a path into runs of connected segments."""
        chains: list[list[tuple[str, list]]] = []
        last = None

        def add(kind: str, pts: list) -> None:
            nonlocal last
            if last is None or math.dist(last, pts[0]) > 1e-3:
                chains.append([])
            chains[-1].append((kind, pts))
            last = pts[-1]

        for item in items:
            op = item[0]
            if op == "l":
                add("l", [self._pt(item[1]), self._pt(item[2])])
            elif op == "c":
                add("c", [self._pt(p) for p in item[1:5]])
            elif op == "re":
                r = item[1]
                ring = [(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1), (r.x0, r.y0)]
                ring = [self._pt(p) for p in ring]
                last = None
                for a, b in zip(ring, ring[1:], strict=False):
                    add("l", [a, b])
                last = None
            elif op == "qu":
                q = item[1]
                ring = [self._pt(p) for p in (q.ul, q.ur, q.lr, q.ll, q.ul)]
                last = None
                for a, b in zip(ring, ring[1:], strict=False):
                    add("l", [a, b])
                last = None
        return chains

    def _stroke(self, chain, layer: str) -> None:
        """Emit lines and arcs, recognising arcs drawn as Beziers or short chords."""
        run: list[tuple[float, float]] = []

        def flush() -> None:
            if len(run) >= 2:
                self._polyline(run, layer)
            run.clear()

        i = 0
        while i < len(chain):
            kind, pts = chain[i]
            if kind == "c":
                flush()
                curve = [pts]
                while i + 1 < len(chain) and chain[i + 1][0] == "c":
                    i += 1
                    curve.append(chain[i][1])
                self._curve(curve, layer)
            else:
                if not run:
                    run.append(pts[0])
                run.append(pts[1])
            i += 1
        flush()

    def _curve(self, curves, layer: str) -> None:
        samples: list[tuple[float, float]] = []
        for c in curves:
            pts = _bezier(c, 12)
            samples.extend(pts if not samples else pts[1:])
        arc = fit_arc(samples)
        if arc:
            self._add_arc(arc, layer)
        else:
            for a, b in zip(samples, samples[1:], strict=False):
                self._add_line(a, b, layer)

    def _polyline(self, pts, layer: str) -> None:
        start = 0
        n = len(pts)
        while start < n - 1:
            end = _arc_run_end(pts, start)
            if end - start >= 5:
                arc = fit_arc(pts[start : end + 1])
                if arc:
                    self._add_arc(arc, layer)
                    start = end
                    continue
            self._add_line(pts[start], pts[start + 1], layer)
            start += 1

    def _add_line(self, a, b, layer: str) -> None:
        if math.dist(a, b) > 1e-4:
            self.out.lines.append(LinePrimitive(id=self._id(), p0=a, p1=b, layer=layer))

    def _add_arc(self, arc, layer: str) -> None:
        center, radius, a0, a1 = arc
        self.out.arcs.append(
            ArcPrimitive(
                id=self._id(), center=center, radius=radius, start_angle=a0, end_angle=a1, layer=layer
            )
        )

    def _fill(self, chains, layer: str) -> None:
        for chain in chains:
            pts: list[tuple[float, float]] = []
            for kind, seg in chain:
                seg = _bezier(seg, 6) if kind == "c" else seg
                pts.extend(seg if not pts else seg[1:])
            if len(pts) < 3:
                continue
            xs, ys = zip(*pts, strict=True)
            area = (max(xs) - min(xs)) * (max(ys) - min(ys))
            if area > 0.9 * self.page_area:
                self.skipped["page background"] += 1
            elif area < 0.5:
                self.skipped["tiny filled shapes"] += 1
            else:
                self.out.hatches.append(
                    HatchPrimitive(id=self._id(), boundary=pts, pattern="SOLID", layer=layer)
                )

    def texts(self, pg) -> None:
        for block in pg.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                text = "".join(s["text"] for s in line["spans"]).strip()
                if not text:
                    continue
                dx, dy = line["dir"]
                x0, y0, x1, y1 = line["bbox"]
                self.out.texts.append(
                    TextPrimitive(
                        id=self._id(),
                        text=text,
                        position=self._pt(((x0 + x1) / 2, (y0 + y1) / 2)),
                        height=float(line["spans"][0]["size"]),
                        rotation=math.degrees(math.atan2(-dy, dx)),
                        layer=TEXT_LAYER,
                    )
                )
        for annot in pg.annots() or ():
            info = annot.info
            if "SHX" not in (info.get("title") or "").upper():
                continue
            text = (info.get("content") or "").strip()
            if text:
                r = annot.rect
                self.out.texts.append(
                    TextPrimitive(
                        id=self._id(),
                        text=text,
                        position=self._pt(((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)),
                        height=float(min(r.width, r.height)) or 1.0,
                        rotation=90.0 if r.height > r.width * 1.5 else 0.0,
                        layer=TEXT_LAYER,
                    )
                )


def _pen_name(d: dict) -> str:
    color = d.get("color") or d.get("fill") or (0, 0, 0)
    rgb = "".join(f"{round(c * 255):02X}" for c in color[:3])
    return f"PEN #{rgb} {d.get('width') or 0:.2f}"


def _bezier(c, n: int) -> list[tuple[float, float]]:
    t = np.linspace(0, 1, n + 1)[:, None]
    p = np.asarray(c, dtype=float)
    pts = (1 - t) ** 3 * p[0] + 3 * (1 - t) ** 2 * t * p[1] + 3 * (1 - t) * t**2 * p[2] + t**3 * p[3]
    return [tuple(map(float, q)) for q in pts]


def _turn(a, b, c) -> float:
    d = math.atan2(c[1] - b[1], c[0] - b[0]) - math.atan2(b[1] - a[1], b[0] - a[0])
    return math.degrees((d + math.pi) % (2 * math.pi) - math.pi)


def _arc_run_end(pts, start: int) -> int:
    """Last index reachable from ``start`` with steady small turns, as arc chords have."""
    end = start + 1
    first = None
    while end + 1 < len(pts):
        t = _turn(pts[end - 1], pts[end], pts[end + 1])
        if not 0.3 < abs(t) < 25:
            break
        if first is None:
            first = t
        elif t * first < 0 or abs(t - first) > max(2.0, abs(first) * 0.6):
            break
        end += 1
    return end


def fit_arc(points) -> tuple[tuple[float, float], float, float, float] | None:
    """Least-squares circle. Returns (centre, radius, start, end) or None if not an arc."""
    p = np.asarray(points, dtype=float)
    if len(p) < 4:
        return None
    mean = p.mean(axis=0)
    q = p - mean
    a = np.c_[2 * q, np.ones(len(q))]
    try:
        sol, *_ = np.linalg.lstsq(a, (q**2).sum(axis=1), rcond=None)
    except np.linalg.LinAlgError:
        return None
    r2 = sol[2] + sol[0] ** 2 + sol[1] ** 2
    if r2 <= 0:
        return None
    r = math.sqrt(r2)
    span = float(np.ptp(p, axis=0).max())
    if r > span * 50:
        return None
    residual = np.abs(np.hypot(q[:, 0] - sol[0], q[:, 1] - sol[1]) - r).max()
    if residual > max(0.004 * r, 0.02):
        return None
    center = (float(sol[0] + mean[0]), float(sol[1] + mean[1]))
    ang = np.unwrap(np.arctan2(p[:, 1] - center[1], p[:, 0] - center[0]))
    a0, a1 = math.degrees(ang[0]), math.degrees(ang[-1])
    if a1 < a0:
        a0, a1 = a1, a0
    if a1 - a0 < 5:
        return None
    if a1 - a0 >= 359:
        return center, r, 0.0, 360.0
    return center, r, a0 % 360, a1 % 360
