"""Tileable textures generated in code, so the product ships no third-party image assets."""

from __future__ import annotations

import hashlib
import io
from functools import lru_cache

import numpy as np
from PIL import Image

from shared.contracts.concept import MaterialSpec

SIZE = 512
#: Real-world width of one tile, metres.
TILE_METRES = {"PLASTER": 2.0, "BRICK": 1.8, "STONE": 2.4, "WOOD": 1.2, "CONCRETE": 2.4, "TILE": 2.0, "METAL": 1.0}


def srgb_to_linear(hex_color: str) -> tuple[float, float, float]:
    rgb = np.array([int(hex_color[i : i + 2], 16) / 255 for i in (1, 3, 5)])
    lin = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    return tuple(float(v) for v in lin)


def _noise(rng, cells: int, stretch: int = 1) -> np.ndarray:
    """Smooth periodic noise in [0, 1]."""
    grid = rng.random((cells, max(1, cells // stretch)))
    out = np.zeros((SIZE, SIZE))
    ys, xs = np.linspace(0, grid.shape[0], SIZE, endpoint=False), np.linspace(0, grid.shape[1], SIZE, endpoint=False)
    y0, x0 = ys.astype(int), xs.astype(int)
    fy, fx = ys - y0, xs - x0
    fy, fx = fy * fy * (3 - 2 * fy), fx * fx * (3 - 2 * fx)
    y1, x1 = (y0 + 1) % grid.shape[0], (x0 + 1) % grid.shape[1]
    top = grid[y0][:, x0] * (1 - fx) + grid[y0][:, x1] * fx
    low = grid[y1][:, x0] * (1 - fx) + grid[y1][:, x1] * fx
    out = top * (1 - fy)[:, None] + low * fy[:, None]
    return out


def _fractal(rng, start: int = 4, octaves: int = 5) -> np.ndarray:
    total, amp, out = 0.0, 1.0, np.zeros((SIZE, SIZE))
    for i in range(octaves):
        out += amp * _noise(rng, start * 2**i)
        total += amp
        amp *= 0.55
    return out / total


def _courses(rng, rows: int, columns: int, joint: float, stagger: bool = True):
    """Block pattern: (mask of blocks, per-block random value)."""
    y, x = np.mgrid[0:SIZE, 0:SIZE] / SIZE
    row = np.floor(y * rows).astype(int)
    shift = (row % 2) * 0.5 if stagger else 0.0
    col = np.floor((x * columns + shift) % columns).astype(int)
    fy, fx = (y * rows) % 1, (x * columns + shift) % 1
    jy, jx = joint * rows, joint * columns
    edge = np.minimum(np.minimum(fy, 1 - fy) / jy, np.minimum(fx, 1 - fx) / jx)
    tint = rng.random((rows, columns))[row, col]
    return np.clip(edge * 2 - 1, 0, 1), tint


def _pattern(kind: str, rng) -> tuple[np.ndarray, np.ndarray, np.ndarray | None]:
    """(brightness around 1, height, joint mask) for a texture kind."""
    grain = rng.random((SIZE, SIZE))
    if kind == "PLASTER":
        f = _fractal(rng, 4, 6)
        return 1 + 0.05 * (f - 0.5) + 0.02 * (grain - 0.5), 0.5 * f + 0.5 * grain, None
    if kind == "CONCRETE":
        f = _fractal(rng, 3, 6)
        pits = (_noise(rng, 90) > 0.93).astype(float)
        return 1 + 0.16 * (f - 0.5) - 0.08 * pits, 0.6 * f - 0.6 * pits + 0.15 * grain, None
    if kind == "BRICK":
        mask, tint = _courses(rng, 24, 8, 0.0028)
        f = _fractal(rng, 8, 5)
        return 0.86 + 0.30 * (tint - 0.35) + 0.12 * (f - 0.5), mask + 0.15 * f, 1 - mask
    if kind == "STONE":
        mask, tint = _courses(rng, 8, 4, 0.004)
        f = _fractal(rng, 6, 6)
        return 0.88 + 0.28 * (tint - 0.4) + 0.25 * (f - 0.5), mask + 0.6 * f, 1 - mask
    if kind == "WOOD":
        boards = 8
        y, x = np.mgrid[0:SIZE, 0:SIZE] / SIZE
        board = np.floor(x * boards).astype(int)
        gap = np.clip(np.minimum((x * boards) % 1, 1 - (x * boards) % 1) * 28, 0, 1)
        fibre = np.array([_noise(rng, 128, 1) for _ in range(1)])[0]
        fibre = np.repeat(fibre[:: SIZE // 16][:16], SIZE // 16, axis=0)[:SIZE]
        fibre = (fibre + np.roll(fibre, 7, axis=0) + np.roll(fibre, 15, axis=0)) / 3
        tint = rng.random(boards)[board]
        return 0.85 + 0.25 * (tint - 0.4) + 0.35 * (fibre - 0.5), gap + 0.12 * fibre, 1 - gap
    if kind == "TILE":
        rows, cols = 6, 10
        y, x = np.mgrid[0:SIZE, 0:SIZE] / SIZE
        wave = np.abs(np.sin(np.pi * x * cols))
        lap = 1 - (y * rows) % 1
        row, col = np.floor(y * rows).astype(int), np.floor(x * cols).astype(int)
        tint = rng.random((rows, cols))[row, col]
        shade = 0.55 + 0.45 * np.clip(wave * 1.6, 0, 1)
        return (0.80 + 0.35 * (tint - 0.3)) * shade * (0.80 + 0.2 * np.clip(lap * 6, 0, 1)), wave + 0.8 * lap, None
    f = _noise(rng, 4) * 0.5 + 0.5 * _noise(rng, 128, 32)
    return 1 + 0.05 * (f - 0.5), 0.2 * f, None


def _normal_map(height: np.ndarray, strength: float) -> np.ndarray:
    dx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * strength
    dy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) * strength
    n = np.dstack([-dx, dy, np.ones_like(height)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return ((n * 0.5 + 0.5) * 255).round().astype(np.uint8)


STRENGTH = {"PLASTER": 0.25, "CONCRETE": 0.5, "BRICK": 1.6, "STONE": 1.4, "WOOD": 0.8, "TILE": 2.2, "METAL": 0.2}
MORTAR = np.array([0.72, 0.70, 0.66])


@lru_cache(maxsize=64)
def _images(kind: str, color: str) -> tuple[bytes, bytes]:
    seed = int.from_bytes(hashlib.sha256(kind.encode()).digest()[:4], "little")
    bright, height, joints = _pattern(kind, np.random.default_rng(seed))
    base = np.array([int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)])
    rgb = base[None, None, :] * bright[:, :, None]
    if joints is not None:
        dark = MORTAR if kind in ("BRICK", "STONE") else base * 0.45
        rgb = rgb * (1 - joints[:, :, None]) + dark * joints[:, :, None]
    return _jpeg((np.clip(rgb, 0, 1) * 255).round().astype(np.uint8)), _jpeg(_normal_map(height, STRENGTH[kind]))


def _jpeg(pixels: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(pixels, "RGB").save(buf, "JPEG", quality=88, subsampling=0)
    return buf.getvalue()


def textures(material: MaterialSpec) -> tuple[bytes, bytes] | None:
    """(colour, normal) JPEG images, or None for plain materials."""
    if material.texture == "NONE":
        return None
    return _images(material.texture, material.base_color.upper())
