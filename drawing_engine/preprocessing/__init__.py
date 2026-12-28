"""Clean up scanned drawings: judge quality, straighten and separate ink from paper."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

MIN_SIDE = 900  # pixels on the longer side
MAX_SIDE = 6000
MIN_SHARPNESS = 0.055
MIN_CONTRAST = 45


@dataclass(frozen=True)
class ScanQuality:
    width: int
    height: int
    sharpness: float  # edge steepness relative to contrast; a blurred scan scores low
    contrast: float  # grey levels between ink and paper
    skew: float  # degrees corrected

    @property
    def problem(self) -> str | None:
        if max(self.width, self.height) < MIN_SIDE:
            return (
                f"The image is only {self.width} x {self.height} pixels. Scan it at 200 dpi or more, "
                "or upload the DXF or PDF from AutoCAD."
            )
        if self.contrast < MIN_CONTRAST:
            return "The lines are too faint to read. Scan it with higher contrast, or upload the DXF or PDF."
        if self.sharpness < MIN_SHARPNESS:
            return "The image is too blurry to measure from. Scan it again, or upload the DXF or PDF."
        return None


def prepare(gray: np.ndarray) -> tuple[np.ndarray, np.ndarray, ScanQuality]:
    """(ink as 255 on 0, straightened grey image, quality measured before any clean-up)."""
    h, w = gray.shape
    paper, ink_level = np.percentile(gray, 80), np.percentile(gray, 0.5)
    contrast = float(paper - ink_level)
    steep = np.abs(cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=1)) + np.abs(cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=1))
    edges = steep[steep > 0.05 * max(contrast, 1)]
    sharpness = float(np.percentile(edges, 95) / (max(contrast, 1) * 2) / 4) if edges.size else 0.0
    if max(h, w) > MAX_SIDE:
        k = MAX_SIDE / max(h, w)
        gray = cv2.resize(gray, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    skew = _skew(_ink(gray))
    if abs(skew) > 0.05:
        centre = (gray.shape[1] / 2, gray.shape[0] / 2)
        turn = cv2.getRotationMatrix2D(centre, float(skew), 1.0)
        gray = cv2.warpAffine(gray, turn, (gray.shape[1], gray.shape[0]), flags=cv2.INTER_LINEAR, borderValue=255)
    return _ink(gray), gray, ScanQuality(w, h, round(sharpness, 4), round(contrast, 1), round(float(skew), 2))


def _ink(gray: np.ndarray) -> np.ndarray:
    """Pixels darker than the local paper, keeping hairlines and dropping specks."""
    paper = cv2.blur(cv2.dilate(gray, np.ones((15, 15), np.uint8)), (31, 31)).astype(np.float32)
    darker = paper - gray
    limit = 0.3 * max(float(np.percentile(darker, 99.5)), 1.0)
    ink = (darker > limit).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    keep = stats[:, cv2.CC_STAT_AREA] >= 8
    keep[0] = False
    return keep[labels].astype(np.uint8) * 255


def _skew(ink: np.ndarray) -> float:
    """Small rotation of the sheet, from long lines. Large turns are left for the user."""
    lines = cv2.HoughLinesP(ink, 1, np.pi / 1800, 200, minLineLength=max(ink.shape) // 12, maxLineGap=4)
    if lines is None:
        return 0.0
    p = lines.reshape(-1, 4).astype(float)
    angle = np.degrees(np.arctan2(p[:, 3] - p[:, 1], p[:, 2] - p[:, 0]))
    off = (angle + 45) % 90 - 45
    size = np.hypot(p[:, 2] - p[:, 0], p[:, 3] - p[:, 1])
    near = np.abs(off) < 5
    if not near.any():
        return 0.0
    order = np.argsort(off[near])
    weight = np.cumsum(size[near][order])
    rough = float(off[near][order][np.searchsorted(weight, weight[-1] / 2)])
    # Hough only resolves about 0.1 degree, which moves a long wall by a pixel or two.
    ends = p[near]
    steps = np.linspace(0, 1, 60)
    x = (ends[:, [0]] + (ends[:, [2]] - ends[:, [0]]) * steps).ravel().astype(int)
    y = (ends[:, [1]] + (ends[:, [3]] - ends[:, [1]]) * steps).ravel().astype(int)
    r = 2
    offsets = np.arange(-r, r + 1)
    px = np.clip(x[:, None] + offsets, 0, ink.shape[1] - 1)
    py = np.clip(y[:, None] + offsets, 0, ink.shape[0] - 1)
    flat = np.repeat(np.abs(ends[:, 3] - ends[:, 1]) < np.abs(ends[:, 2] - ends[:, 0]), 60)
    level_y = np.repeat(y[:, None], 2 * r + 1, 1)
    level_x = np.repeat(x[:, None], 2 * r + 1, 1)
    on_flat = (ink[py, level_x] > 0) & flat[:, None]
    on_tall = (ink[level_y, px] > 0) & ~flat[:, None]

    def sharp(angle: float) -> float:
        a = np.radians(angle)
        across = np.concatenate(
            [
                (py * np.cos(a) - level_x * np.sin(a))[on_flat],
                (px * np.cos(a) + level_y * np.sin(a))[on_tall] + 4 * max(ink.shape),
            ]
        )
        counts = np.bincount((across - across.min()).astype(int))
        return float((counts.astype(float) ** 2).sum())

    return max(np.arange(rough - 0.2, rough + 0.2001, 0.02), key=sharp)
