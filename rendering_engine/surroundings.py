"""Where plants stand around the house in a presentation picture. Pure maths, no Blender.

Positions are as seen from the road: ``u`` to the right, ``v`` towards the viewer. Plants are only in
pictures. They are never part of the model or of any export.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

Box = tuple[float, float, float, float]  # u0, v0, u1, v1


@dataclass(frozen=True)
class Axes:
    """Plan coordinates to road coordinates and back."""

    front: float

    def uv(self, x: float, y: float) -> tuple[float, float]:
        a = math.radians(self.front)
        ox, oy = math.cos(a), math.sin(a)
        return -oy * x + ox * y, ox * x + oy * y

    def xy(self, u: float, v: float) -> tuple[float, float]:
        a = math.radians(self.front)
        ox, oy = math.cos(a), math.sin(a)
        return -oy * u + ox * v, ox * u + oy * v


@dataclass(frozen=True)
class Plant:
    kind: str
    u: float
    v: float
    scale: float
    turn: float  # degrees
    z: float = 0.0


def planting(house: Box, setting: dict[str, Box], entrance_right: bool = True) -> list[Plant]:
    """``setting`` maps the IDs of ground and wall parts in the model to their boxes."""
    rng = random.Random(7)
    out: list[Plant] = []
    u0, v0, u1, v1 = house
    width = u1 - u0

    def add(kind, u, v, scale, wobble=0.12, z=0.0) -> None:
        out.append(Plant(kind, u, v, scale * rng.uniform(1 - wobble, 1 + wobble), rng.uniform(0, 360), z))

    plot = setting.get("PAVING-S-YARD", (u0 - 1.0, v0 - 1.0, u1 + 1.0, v1))
    left, right, rear = min(u0, plot[0]), max(u1, plot[2]), min(v0, plot[1])
    side = 1 if entrance_right else -1

    # trees behind the house and a hedge on both sides of the plot
    for i in range(9):
        u = (u0 + u1) / 2 + (i - 4) * 5.5 + rng.uniform(-1, 1)
        add("tree", u, rear - rng.uniform(5, 9), 0.42, 0.18)
    for edge, d in ((left, -1), (right, 1)):
        for i in range(8):
            add("bush", edge + d * rng.uniform(0.8, 1.5), v1 - 2.0 - i * 1.5, 1.7, 0.2)
        for i in range(9):
            add("hedge", edge + d * (1.7 + i * 1.7), v1 - 3.6 - rng.uniform(0, 0.8), 1.05, 0.12)
        for i in range(7):
            add("bush", edge + d * (2.4 + i * 1.5), v1 - 3.0 - rng.uniform(0, 2.5), 2.1, 0.2)
    outer = right if side > 0 else left
    add("palm", outer + side * 1.1, v1 - 2.6, 1.0, 0.02)
    add("palm", (left if side > 0 else right) - side * 6.5, v1 - 9.0, 1.05, 0.05)

    beds = setting.get("LAWN-S-YARD")
    if beds:
        b0, back, b1, fence = beds
        if side < 0:
            b0, b1 = b1, b0
        depth = fence - back

        def along(t: float) -> float:
            return b0 + t * (b1 - b0)

        add("areca", along(1.0) - (0.15 if side > 0 else -0.15), back + 0.24 * depth, 1.45, 0.04)
        add("areca", along(0.80), back + 0.50 * depth, 1.0, 0.05)
        add("nest", along(0.36), back + 0.62 * depth, 1.75, 0.05)
        add("areca", along(0.12), back + 0.45 * depth, 1.05, 0.05)
        n = max(3, round(abs(b1 - b0) / 0.45))
        for i in range(n):
            t = (i + 0.5) / n
            add("shrub", along(t), fence - 0.55 - rng.uniform(0, 0.12), 1.25, 0.1)
            add("nest" if i % 2 else "leafy", along(t), back + 0.62 * depth + rng.uniform(-0.2, 0.2), 0.8)

    verge, mouth = setting.get("LAWN-S-VERGE"), setting.get("PAVING-S-MOUTH")
    if verge and mouth:
        edge = verge[1]
        drive = (mouth[0] + 0.45, mouth[2] - 0.45)
        for a, b in ((max(verge[0], left - 5), drive[0] - 0.55), (drive[1] + 0.55, min(verge[2], right + 5))):
            n = max(0, round((b - a) / 0.42))
            for i in range(n):
                u = a + (i + 0.5) * (b - a) / n
                if i % 6 == (0 if a > drive[1] else (n - 1) % 6):
                    add("areca", u, edge + 0.40, 0.62, 0.10)
                    continue
                add("shrub", u, edge + 0.26, 0.95, 0.12)
                if i % 3 == 1:
                    add("nest", u + 0.2, edge + 0.58, 0.55)
                elif i % 3 == 2:
                    add("fern", u, edge + 0.60, 0.5)
        # a young tree on the verge, on the side away from the entrance
        add("young", (left + 0.85) if side > 0 else (right - 0.85), edge + 0.66, 1.0, 0.02)
        add("near", (left - 5.2) if side > 0 else (right + 5.2), edge + 0.6, 0.36, 0.02)
        # across the road and behind the camera, for reflections in the windows
        beyond = max(30.0, 1.4 * width + 6.0)
        for i in range(6):
            add("far", (u0 + u1) / 2 + (i - 2.5) * 6 + rng.uniform(-1, 1), v1 + beyond + rng.uniform(0, 3), 0.4, 0.15)
    elif width:
        for i in range(max(2, round(width / 1.6))):
            add("fern", u0 + (i + 0.5) * 1.6, v1 + 0.9, 0.8)
    return out
