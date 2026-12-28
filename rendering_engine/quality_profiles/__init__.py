"""Image size and sampling for each quality level. CPU rendering, so high quality is slow."""

from __future__ import annotations

from dataclasses import dataclass

from shared.enums import RenderQuality


@dataclass(frozen=True)
class Profile:
    width: int
    height: int
    samples: int
    noise_threshold: float


PROFILES = {
    RenderQuality.DRAFT: Profile(960, 540, 24, 0.10),
    RenderQuality.STANDARD: Profile(1600, 900, 96, 0.03),
    RenderQuality.HIGH: Profile(2560, 1440, 256, 0.01),
}
