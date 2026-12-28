"""Tileable textures: photographs from ``assets/textures`` where there is one, otherwise made in code.

The photographs are CC0 (see ``assets/README.md``). Each is tinted so that its average is exactly the
colour the design asks for, which keeps colour changes and colour checks meaningful.
"""

from __future__ import annotations

import hashlib
import io
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

from shared.contracts.concept import MaterialSpec

SIZE = 512
#: Real-world width of one tile, metres.
TILE_METRES = {
    "PLASTER": 3.2, "BRICK": 1.0, "STONE": 1.15, "WOOD": 1.5, "CONCRETE": 2.7, "TILE": 2.5, "METAL": 1.0,
    "TRAVERTINE": 2.4, "SLATE": 2.3, "VENEER": 1.2, "PAVERS": 1.6, "ASPHALT": 2.0, "GRASS": 2.0,
}  # fmt: skip
PHOTOS = Path(__file__).resolve().parent.parent / "assets" / "textures"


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


def _bands(rng, rows: int) -> np.ndarray:
    """Noise drawn out sideways, as in cut stone."""
    grid = rng.random((rows, 3))
    ys, xs = np.linspace(0, rows, SIZE, endpoint=False), np.linspace(0, 3, SIZE, endpoint=False)
    xs = xs[None, :].repeat(SIZE, 0)
    ys = (ys[:, None] + 0.35 * np.sin(2 * np.pi * xs / 3 + 1.3)) % rows
    y0, x0 = ys.astype(int) % rows, xs.astype(int) % 3
    fy, fx = ys % 1, xs % 1
    fy, fx = fy * fy * (3 - 2 * fy), fx * fx * (3 - 2 * fx)
    y1, x1 = (y0 + 1) % rows, (x0 + 1) % 3
    return (grid[y0, x0] * (1 - fx) + grid[y0, x1] * fx) * (1 - fy) + (grid[y1, x0] * (1 - fx) + grid[y1, x1] * fx) * fy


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
    if kind == "VENEER":
        fibre = _noise(rng, 128, 1)
        fibre = np.repeat(fibre[:: SIZE // 8][:8], SIZE // 8, axis=0)[:SIZE]
        return 0.9 + 0.22 * (fibre - 0.5) + 0.08 * (_fractal(rng, 2, 3) - 0.5), 0.1 * fibre, None
    if kind == "TRAVERTINE":
        # Wide horizontal veins in large tiles with fine joints.
        mask, tint = _courses(rng, 4, 2, 0.0014, stagger=False)
        veins = sum(a * _bands(rng, n) for n, a in ((24, 0.45), (64, 0.35), (170, 0.20)))
        pores = (_bands(rng, 200) > 0.80) & (_noise(rng, 60) > 0.72)
        return (0.97 + 0.07 * (tint - 0.5) + 0.20 * (veins - 0.5) - 0.10 * pores, mask + 0.25 * veins - 0.4 * pores, 1 - mask)
    if kind == "SLATE":
        mask, tint = _courses(rng, 4, 3, 0.002)
        f = _fractal(rng, 5, 6)
        return 0.95 + 0.14 * (tint - 0.5) + 0.35 * (f - 0.5), mask + 0.9 * f, 1 - mask
    if kind == "PAVERS":
        mask, tint = _courses(rng, 16, 8, 0.0022)
        return 0.92 + 0.30 * (tint - 0.45) + 0.10 * (grain - 0.5), mask + 0.10 * grain, 1 - mask
    if kind == "ASPHALT":
        stones = _noise(rng, 256)
        return 0.96 + 0.42 * (stones - 0.5) + 0.10 * (_fractal(rng, 3, 4) - 0.5) + 0.12 * (grain - 0.5), stones + 0.4 * grain, None
    if kind == "GRASS":
        f = _fractal(rng, 10, 5)
        return 0.9 + 0.5 * (f - 0.5) + 0.35 * (grain - 0.5), f + 0.6 * grain, None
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


STRENGTH = {
    "PLASTER": 0.25, "CONCRETE": 0.5, "BRICK": 1.6, "STONE": 1.4, "WOOD": 0.8, "TILE": 2.2, "METAL": 0.2,
    "TRAVERTINE": 0.7, "SLATE": 1.0, "VENEER": 0.3, "PAVERS": 1.2, "ASPHALT": 0.9, "GRASS": 1.5,
}  # fmt: skip
MORTAR = np.array([0.72, 0.70, 0.66])


def _photo(kind: str, layer: str) -> Path | None:
    path = PHOTOS / f"{kind.lower()}_{layer}.jpg"
    return path if path.exists() else None


@lru_cache(maxsize=32)
def _linear(kind: str) -> tuple[np.ndarray, np.ndarray]:
    """(photograph in linear light, its average colour)"""
    with Image.open(_photo(kind, "c")) as im:
        rgb = np.asarray(im.convert("RGB"), dtype=np.float32) / 255
    lin = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    return lin, lin.mean(axis=(0, 1))


def _tinted(kind: str, color: str) -> bytes:
    """Greyish photograph in the wanted colour: shade from the picture, average from the design."""
    lin, mean = _linear(kind)
    want = np.array(srgb_to_linear(color), dtype=np.float32)
    grey = (lin / mean).mean(axis=2, keepdims=True)
    out = np.clip((0.55 * lin / mean + 0.45 * grey) * want, 0, 1)
    out = np.where(out <= 0.0031308, out * 12.92, 1.055 * out ** (1 / 2.4) - 0.055)
    return _jpeg((out * 255).round().astype(np.uint8))


@lru_cache(maxsize=64)
def _images(kind: str, color: str) -> tuple[bytes, bytes]:
    if _photo(kind, "c") and _photo(kind, "n"):
        return _tinted(kind, color), _photo(kind, "n").read_bytes()
    seed = int.from_bytes(hashlib.sha256(kind.encode()).digest()[:4], "little")
    bright, height, joints = _pattern(kind, np.random.default_rng(seed))
    base = np.array([int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)])
    rgb = base[None, None, :] * bright[:, :, None]
    if joints is not None:
        dark = MORTAR if kind in ("BRICK", "STONE") else base * (0.68 if kind == "TRAVERTINE" else 0.45)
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


@lru_cache(maxsize=32)
def roughness_map(kind: str, metallic: float = 0.0) -> bytes | None:
    """glTF layout: roughness in green, metal in blue. None where the material has one value all over."""
    path = _photo(kind, "r")
    if path is None:
        return None
    with Image.open(path) as im:
        rough = np.asarray(im.convert("L").resize((SIZE, SIZE)))
    # The design's roughness stays the average; the picture only varies it.
    rough = np.clip(rough.astype(np.float32) / max(1.0, rough.mean()) * 200, 60, 255).round().astype(np.uint8)
    return _jpeg(np.dstack([np.full_like(rough, 255), rough, np.full_like(rough, round(255 * min(1.0, metallic)))]))
