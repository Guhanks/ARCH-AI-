"""Scanned or photographed plans: a basic path that always needs review.

Only straight horizontal, vertical and long sloping strokes are recovered. Curved
walls and door swings are not, so doors appear as plain gaps for the user to label.
The scale is never guessed from a picture.
"""

from __future__ import annotations

from itertools import pairwise

import cv2
import numpy as np
from scipy import ndimage

from drawing_engine.ingestion.file_classifier import UnsupportedFile
from drawing_engine.ocr import read_words
from drawing_engine.preprocessing import ScanQuality, prepare
from shared.contracts.drawing import DrawingPrimitives, LinePrimitive, TextPrimitive

WALL_LAYER = "SCAN WALLS"
OTHER_LAYER = "SCAN OTHER LINES"
TEXT_LAYER = "SCAN TEXT"


class PoorScan(UnsupportedFile):
    """The picture is not good enough to measure from."""


def read_image(data: bytes) -> tuple[DrawingPrimitives, ScanQuality]:
    gray = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE)
    if gray is None:
        raise UnsupportedFile("The image could not be opened.")
    ink, gray, quality = prepare(gray)
    if quality.problem:
        raise PoorScan(quality.problem)
    height = ink.shape[0]
    out = DrawingPrimitives(source_kind="RASTER", unit_name="pixel")
    words = read_words(cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR))
    for i, w in enumerate(words):
        x0, y0, x1, y1 = w.box
        out.texts.append(
            TextPrimitive(id=f"T{i}", text=w.text, position=(x0, height - y1), height=y1 - y0, layer=TEXT_LAYER)
        )
        ink[max(0, int(y0)) : int(y1) + 1, max(0, int(x0)) : int(x1) + 1] = 0
    pen = _pen_width(ink)
    strokes = _by_weight(_strokes(ink, pen), gray)
    for i, (x0, y0, x1, y1, layer) in enumerate(strokes):
        out.lines.append(
            LinePrimitive(id=f"S{i}", p0=(float(x0), float(height - y0)), p1=(float(x1), float(height - y1)), layer=layer)
        )
    if not out.lines:
        raise PoorScan("No wall lines could be found in this image.")
    return out, quality


def _by_weight(strokes, gray: np.ndarray):
    """Walls are drawn heavier than windows, stairs and dimensions.

    A window line continues straight on from the wall face, so one stroke may need
    cutting where its weight changes.
    """
    dark = cv2.blur(255.0 - gray.astype(np.float32), (5, 5))
    profiles = []
    for x0, y0, x1, y1, _ in strokes:
        n = max(2, int(max(abs(x1 - x0), abs(y1 - y0))) + 1)
        x = np.clip(np.linspace(x0, x1, n).round().astype(int), 0, gray.shape[1] - 1)
        y = np.clip(np.linspace(y0, y1, n).round().astype(int), 0, gray.shape[0] - 1)
        profiles.append(dark[y, x])
    if not profiles:
        return strokes
    heavy = float(np.percentile(np.concatenate(profiles), 75))
    out = []
    for (x0, y0, x1, y1, _), profile in zip(strokes, profiles, strict=True):
        n = len(profile)
        # A running median ignores the short dark spots where another line crosses.
        bold = ndimage.median_filter(profile, size=min(n, 21), mode="nearest") >= 0.7 * heavy
        cuts = [0, *(np.nonzero(np.diff(bold.astype(int)))[0] + 1), n]
        for lo, hi in pairwise(cuts):
            t0, t1 = lo / (n - 1), min(hi, n - 1) / (n - 1)
            if hi - lo >= 3:
                out.append(
                    (x0 + (x1 - x0) * t0, y0 + (y1 - y0) * t0, x0 + (x1 - x0) * t1, y0 + (y1 - y0) * t1,
                     WALL_LAYER if bold[lo] else OTHER_LAYER)
                )  # fmt: skip
    return out


def _pen_width(ink: np.ndarray) -> float:
    """Typical stroke width in pixels."""
    d = cv2.distanceTransform((ink > 0).astype(np.uint8), cv2.DIST_L2, 3)
    ridge = d[(d > 0) & (d >= cv2.dilate(d, np.ones((3, 3), np.uint8)) - 1e-6)]
    return float(2 * np.median(ridge)) if ridge.size else 2.0


def _strokes(ink: np.ndarray, pen: float) -> list[tuple[float, float, float, float, str]]:
    out = []
    reach = max(12, int(pen * 6))
    rest = ink.copy()
    for flip in (False, True):
        img = ink.T if flip else ink
        # Thickening by a pixel stops a wall that is very slightly tilted breaking into pieces.
        thick = cv2.dilate(np.ascontiguousarray(img), np.ones((3, 1), np.uint8))
        runs = cv2.erode(cv2.morphologyEx(thick, cv2.MORPH_OPEN, np.ones((1, reach), np.uint8)), np.ones((3, 1), np.uint8))
        count, _, stats, _ = cv2.connectedComponentsWithStats(runs, connectivity=4)
        for x, y, w, h, area in stats[1:count]:
            if area < 0.5 * w * h and h > 3 * pen:  # several strokes joined together
                out += [_turn(s, flip) for s in _rows(runs[y : y + h, x : x + w], x, y)]
            elif h > 2.5 * pen and w > h:  # a filled wall: use both of its faces
                out.append(_turn((x, y, x + w, y, WALL_LAYER), flip))
                out.append(_turn((x, y + h, x + w, y + h, WALL_LAYER), flip))
            else:
                mid = y + (h - 1) / 2
                out.append(_turn((x, mid, x + w - 1, mid, WALL_LAYER), flip))
        part = runs.T if flip else runs
        rest[cv2.dilate(np.ascontiguousarray(part), np.ones((3, 3), np.uint8)) > 0] = 0
    slopes = cv2.HoughLinesP(rest, 1, np.pi / 720, 60, minLineLength=reach * 4, maxLineGap=3)
    if slopes is not None:
        out += [(*map(float, s), OTHER_LAYER) for s in slopes.reshape(-1, 4)[:400]]
    return out


def _rows(patch: np.ndarray, x: int, y: int):
    """Separate horizontal strokes that touch each other inside one blob."""
    out = []
    used = np.zeros(patch.shape[0], bool)
    full = (patch > 0).sum(axis=1)
    for r in np.argsort(-full):
        if used[r] or full[r] < 12:
            continue
        lo = hi = r
        while lo > 0 and full[lo - 1] > 0.6 * full[r]:
            lo -= 1
        while hi < len(full) - 1 and full[hi + 1] > 0.6 * full[r]:
            hi += 1
        used[lo : hi + 1] = True
        cols = np.nonzero(patch[r])[0]
        splits = np.split(cols, np.nonzero(np.diff(cols) > 2)[0] + 1)
        out += [(x + s[0], y + (lo + hi) / 2, x + s[-1], y + (lo + hi) / 2, WALL_LAYER) for s in splits if len(s) >= 12]
    return out


def _turn(s, flip: bool):
    x0, y0, x1, y1, layer = s
    return (y0, x0, y1, x1, layer) if flip else s
