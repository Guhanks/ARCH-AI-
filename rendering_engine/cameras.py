"""Camera placement from the building's size and front direction. Pure maths, no Blender."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import asdict, dataclass

EYE_HEIGHT = 1.70
MARGIN = 0.86  # share of the frame the building may fill
Vec = tuple[float, float, float]


@dataclass(frozen=True)
class Camera:
    view: str
    orthographic: bool
    position: Vec
    forward: Vec
    right: Vec
    up: Vec
    fov_x: float  # degrees; 0 for orthographic
    ortho_width: float  # metres; 0 for perspective
    shift_y: float  # fraction of image width
    width: int
    height: int

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> Camera:
        vectors = {k: tuple(data[k]) for k in ("position", "forward", "right", "up")}
        return cls(**{**data, **vectors})

    def project(self, p: Sequence[float]) -> tuple[float, float] | None:
        """Pixel position of a point, or None if it is behind the camera."""
        d = [a - b for a, b in zip(p, self.position, strict=True)]
        x, y, z = (sum(a * b for a, b in zip(d, axis, strict=True)) for axis in (self.right, self.up, self.forward))
        if self.orthographic:
            scale = self.width / self.ortho_width
        else:
            if z <= 0.01:
                return None
            scale = self.width / (2 * math.tan(math.radians(self.fov_x) / 2)) / z
        return self.width / 2 + x * scale, self.height / 2 - y * scale + self.shift_y * self.width


#: View name -> plan angle offset from the front direction. LEFT and RIGHT are as seen
#: by a person standing in front of the building and facing it.
ELEVATIONS = {"front": 0.0, "rear": 180.0, "left": -90.0, "right": 90.0}


#: Plan angle of the camera for every view, relative to the front direction.
BEARINGS = {**ELEVATIONS, "perspective_front": -36.0, "perspective_rear": 144.0, "aerial": -38.0}


def camera(view: str, lo: Vec, hi: Vec, front: float, width: int, height: int) -> Camera:
    corners = [(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
    middle = tuple((a + b) / 2 for a, b in zip(lo, hi, strict=True))
    if view in ELEVATIONS:
        return _elevation(view, corners, middle, front + BEARINGS[view], width, height)
    if view == "aerial":
        return _aerial(view, corners, middle, front + BEARINGS[view], width, height)
    return _street(view, corners, middle, front + BEARINGS[view], width, height)


def _axes(angle: float, tilt: float = 0.0) -> tuple[Vec, Vec, Vec]:
    """(forward, right, up) looking back at the building from plan direction ``angle``."""
    a, t = math.radians(angle), math.radians(tilt)
    forward = (-math.cos(a) * math.cos(t), -math.sin(a) * math.cos(t), -math.sin(t))
    right = (-math.sin(a), math.cos(a), 0.0)
    up = (
        right[1] * forward[2] - right[2] * forward[1],
        right[2] * forward[0] - right[0] * forward[2],
        right[0] * forward[1] - right[1] * forward[0],
    )
    return forward, right, up


def _dot(a, b) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def _elevation(view, corners, middle, angle, width, height) -> Camera:
    f, r, u = _axes(angle)
    xs = [_dot([a - b for a, b in zip(c, middle, strict=True)], r) for c in corners]
    zs = [c[2] for c in corners]
    span = max(max(xs) - min(xs), (max(zs) - min(zs)) * width / height * 1.15)
    ortho = span / MARGIN
    reach = max(math.dist(c, middle) for c in corners) + 20
    # Ground sits a little above the bottom edge.
    view_height = ortho * height / width
    z = min(zs) + view_height / 2 - 0.16 * view_height
    z = max(z, (min(zs) + max(zs)) / 2 - 0.02 * view_height) if max(zs) > z + view_height / 2 * MARGIN else z
    position = (middle[0] - f[0] * reach, middle[1] - f[1] * reach, z)
    return Camera(view, True, position, f, r, u, 0.0, ortho, 0.0, width, height)


def _street(view, corners, middle, angle, width, height) -> Camera:
    """Eye-level view kept level so walls stay vertical; the frame shifts up instead."""
    f, r, u = _axes(angle)
    fov = 52.0
    tan_x = math.tan(math.radians(fov) / 2)
    tan_y = tan_x * height / width
    target = (middle[0], middle[1], EYE_HEIGHT)
    rel = [[a - b for a, b in zip(c, target, strict=True)] for c in corners]
    depth = [(_dot(d, r), d[2], _dot(d, f)) for d in rel]
    distance = max(abs(x) / (tan_x * MARGIN) - z for x, _, z in depth)
    for _ in range(60):
        ys = [y / (distance + z) for _, y, z in depth]
        if (max(ys) - min(ys)) / 2 <= tan_y * MARGIN:
            break
        distance *= 1.05
    distance = max(distance, 4.0 - min(z for *_, z in depth))
    ys = [y / (distance + z) for _, y, z in depth]
    shift = (max(ys) + min(ys)) / 2 / (2 * tan_x)
    position = tuple(t - distance * a for t, a in zip(target, f, strict=True))
    return Camera(view, False, position, f, r, u, fov, 0.0, shift, width, height)


def _aerial(view, corners, middle, angle, width, height) -> Camera:
    f, r, u = _axes(angle, 38)
    fov = 40.0
    tan_x = math.tan(math.radians(fov) / 2)
    tan_y = tan_x * height / width
    rel = [[a - b for a, b in zip(c, middle, strict=True)] for c in corners]
    distance = max(max(abs(_dot(d, r)) / tan_x, abs(_dot(d, u)) / tan_y) / MARGIN - _dot(d, f) for d in rel)
    position = tuple(m - distance * a for m, a in zip(middle, f, strict=True))
    return Camera(view, False, position, f, r, u, fov, 0.0, 0.0, width, height)
