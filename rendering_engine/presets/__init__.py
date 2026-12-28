"""Lighting presets and sun placement."""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Lighting:
    sun_strength: float
    sun_altitude: float  # degrees, used when the real sun position is unknown
    sun_size: float  # degrees; larger is softer
    sun_color: tuple[float, float, float]
    sky_top: tuple[float, float, float]
    sky_horizon: tuple[float, float, float]
    sky_strength: float
    exposure: float


LIGHTING = {
    "DAY": Lighting(4.6, 42, 0.8, (1.0, 0.93, 0.82), (0.24, 0.42, 0.74), (0.80, 0.85, 0.92), 0.60, 0.15),
    "OVERCAST": Lighting(0.6, 60, 25, (1.0, 1.0, 1.0), (0.62, 0.66, 0.72), (0.82, 0.84, 0.87), 1.15, 0.0),
    "GOLDEN_HOUR": Lighting(3.2, 14, 1.2, (1.0, 0.66, 0.36), (0.22, 0.32, 0.58), (0.98, 0.72, 0.48), 0.6, 0.1),
}


@dataclass(frozen=True)
class Sun:
    plan_angle: float  # direction towards the sun, degrees from +X
    altitude: float
    basis: str  # SOLAR or PRESENTATION


def place_sun(front: float, preset: Lighting, north: float | None, latitude: float | None) -> Sun:
    """Real sun at the equinox when north and latitude are known, otherwise a studio position.

    A studio position is chosen for looks only and says nothing about real sunlight.
    """
    if north is None or latitude is None:
        return Sun((front - 40) % 360, preset.sun_altitude, "PRESENTATION")
    best = None
    for tenth in range(80, 171, 5):  # 08:00 to 17:00 solar time
        hour_angle = math.radians(15 * (tenth / 10 - 12))
        lat = math.radians(latitude)
        altitude = math.asin(math.cos(lat) * math.cos(hour_angle))
        if math.degrees(altitude) < 15:
            continue
        azimuth = math.degrees(math.atan2(math.sin(hour_angle), math.cos(hour_angle) * math.sin(lat))) + 180
        plan = (north - azimuth) % 360
        off = abs((plan - front + 180) % 360 - 180)
        score = abs(off - 45)
        if best is None or score < best[0]:
            best = (score, Sun(plan, math.degrees(altitude), "SOLAR"))
    return best[1] if best else Sun((front - 40) % 360, preset.sun_altitude, "PRESENTATION")
